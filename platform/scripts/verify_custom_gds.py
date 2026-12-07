#!/usr/bin/env python3
"""
Method 1 (Custom GDSII via GitHub Actions Run URL) Clean-Room Verifier.

Downloads the verified `GDSII_MDP` artifact (and optional `GDSII_drawing`) from a
designer's GitHub Actions run (e.g. `TR-1um_MPW_template` or `TR-1um_MPW_template_2027`), renames the single top
cell to the order-scoped canonical name `tr_1um_<project_id>`, runs Clean-Room
KLayout IP62 Mask DRC (0 violations) and optional MPW Precheck, and stages
`output/<project_id>/gds/IP62_<project_id>.gds` for 8x8 shuttle assembly.

Usage:
  python3 platform/scripts/verify_custom_gds.py --project designs/<project_id>
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from config_loader import load_design_and_pdk, repo_root, resolve_output_dir

MAX_ARTIFACT_BYTES = 100 * 1024 * 1024
GITHUB_RUN_URL_RE = re.compile(
    r"^https://github\.com/([A-Za-z0-9](?:[A-Za-z0-9-]{0,38}))/([A-Za-z0-9._-]{1,100})/actions/runs/([0-9]{1,20})/?$"
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def find_klayout() -> str:
    env_bin = os.environ.get("KLAYOUT_BIN", "").strip()
    if env_bin and Path(env_bin).is_file():
        return env_bin
    found = shutil.which("klayout")
    if found:
        return found
    mac_bin = Path("/Applications/klayout.app/Contents/MacOS/klayout")
    if mac_bin.is_file():
        return str(mac_bin)
    raise RuntimeError("klayout binary not found in PATH or KLAYOUT_BIN")


def run_cmd(cmd: list[str], log_path: Path) -> str:
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    log_path.write_text(proc.stdout, encoding="utf-8")
    sys.stdout.write(proc.stdout)
    if proc.returncode != 0:
        raise RuntimeError(f"Command failed (rc={proc.returncode}): {' '.join(cmd)}")
    return proc.stdout


TRANSIENT_HTTP_CODES = {429, 500, 502, 503, 504}


def github_get_json(url: str, token: str, retries: int = 5) -> dict[str, Any]:
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "opensusi-cleanroom-verifier"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    last_exc: Exception | None = None
    for attempt in range(1, retries + 1):
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            last_exc = exc
            if exc.code not in TRANSIENT_HTTP_CODES or attempt == retries:
                raise
            delay = min(2 ** attempt, 20)
            print(
                f"WARN: GitHub API HTTP {exc.code} for {url} (attempt {attempt}/{retries}); retrying in {delay}s...",
                flush=True,
            )
            time.sleep(delay)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_exc = exc
            if attempt == retries:
                raise
            delay = min(2 ** attempt, 20)
            print(
                f"WARN: GitHub API request error ({exc}) for {url} (attempt {attempt}/{retries}); retrying in {delay}s...",
                flush=True,
            )
            time.sleep(delay)
    assert last_exc is not None
    raise last_exc


def download_artifact_zip(url: str, token: str, dst: Path, retries: int = 4) -> None:
    cmd = [
        "curl", "-fsSL",
        "--proto", "=https",
        "--max-redirs", "5",
        "--max-filesize", str(MAX_ARTIFACT_BYTES),
        "--connect-timeout", "20",
        "--max-time", "180",
        "--retry", "3",
        "--retry-delay", "3",
        "--retry-all-errors",
    ]
    if token:
        cmd.extend(["-H", f"Authorization: Bearer {token}"])
    cmd.extend(["-H", "Accept: application/vnd.github+json", "-o", str(dst), url])

    last_exc: Exception | None = None
    for attempt in range(1, retries + 1):
        if dst.exists():
            dst.unlink()
        try:
            subprocess.check_call(cmd)
            if not zipfile.is_zipfile(dst):
                raise RuntimeError(f"Downloaded file is not a valid zip archive: {dst}")
            return
        except Exception as exc:
            last_exc = exc
            if attempt == retries:
                raise
            delay = 3 * (2 ** (attempt - 1))
            print(
                f"WARN: Artifact download failed ({exc}) on attempt {attempt}/{retries}; retrying fresh redirect in {delay}s...",
                flush=True,
            )
            time.sleep(delay)
    assert last_exc is not None
    raise last_exc


def safe_extract_zip(zip_path: Path, unpack_dir: Path) -> list[Path]:
    if unpack_dir.exists():
        shutil.rmtree(unpack_dir)
    unpack_dir.mkdir(parents=True, exist_ok=True)
    root_resolved = unpack_dir.resolve()
    extracted: list[Path] = []
    with zipfile.ZipFile(zip_path, "r") as zf:
        for info in zf.infolist():
            name = info.filename
            if name.endswith("/"):
                continue
            if name.startswith("/") or ".." in Path(name).parts:
                raise RuntimeError(f"Path traversal detected in artifact zip: {name}")
            target = (unpack_dir / name).resolve()
            if not target.is_relative_to(root_resolved):
                raise RuntimeError(f"Path traversal detected in artifact zip: {name}")
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as src, target.open("wb") as out:
                shutil.copyfileobj(src, out)
            extracted.append(target)
    return extracted


def find_single_gds(files: list[Path], label: str) -> Path:
    gds_files = [p for p in files if p.suffix.lower() in (".gds", ".gdsii")]
    if len(gds_files) != 1:
        raise RuntimeError(f"Expected exactly 1 GDS file inside '{label}' artifact, found {len(gds_files)}")
    return gds_files[0]


def rename_top_cell_and_check_bbox(
    klayout: str,
    src_gds: Path,
    dst_gds: Path,
    target_top_cell: str,
    max_width_um: float,
    max_height_um: float,
    work_dir: Path,
    log_path: Path,
) -> str:
    helper = work_dir / "rename_top_cell.py"
    helper.write_text(
        "import sys, pya\n"
        "ly = pya.Layout()\n"
        "ly.read(src_path)\n"
        "tops = ly.top_cells()\n"
        "if len(tops) != 1:\n"
        "    print(f'ERROR: Expected exactly 1 top cell, found {len(tops)}: {[c.name for c in tops]}')\n"
        "    sys.exit(1)\n"
        "top = tops[0]\n"
        "orig_name = top.name\n"
        "dbu = ly.dbu\n"
        "bbox = top.dbbox()\n"
        "w_um = bbox.width()\n"
        "h_um = bbox.height()\n"
        "print(f'ORIGINAL_TOP_CELL={orig_name}')\n"
        "print(f'DBU={dbu}')\n"
        "print(f'BBOX_UM={w_um:.3f}x{h_um:.3f}')\n"
        "if abs(dbu - 0.001) > 1e-9:\n"
        "    print(f'ERROR: Invalid DBU {dbu} (expected 0.001)')\n"
        "    sys.exit(1)\n"
        "if w_um > float(max_w) + 1.0 or h_um > float(max_h) + 1.0:\n"
        "    print(f'ERROR: Die bbox {w_um:.3f}x{h_um:.3f} um exceeds slot limit {max_w}x{max_h} um')\n"
        "    sys.exit(1)\n"
        "if orig_name != target_top:\n"
        "    top.name = target_top\n"
        "ly.write(dst_path)\n"
        "print(f'RENAMED_TOP_CELL={top.name}')\n",
        encoding="utf-8",
    )
    out = run_cmd(
        [
            klayout, "-b", "-r", str(helper),
            "-rd", f"src_path={src_gds}",
            "-rd", f"dst_path={dst_gds}",
            "-rd", f"target_top={target_top_cell}",
            "-rd", f"max_w={max_width_um}",
            "-rd", f"max_h={max_height_um}",
        ],
        log_path,
    )
    m = re.search(r"ORIGINAL_TOP_CELL=(.+)", out)
    return m.group(1).strip() if m else ""


def main() -> None:
    parser = argparse.ArgumentParser(description="Clean-Room Custom GDSII (GitHub Actions Run URL) Verifier")
    parser.add_argument("--project", required=True, help="Project directory (e.g. designs/ord_261203_bk69ca_01)")
    args = parser.parse_args()

    root = repo_root()
    design, pdk, pdir = load_design_and_pdk(args.project, root)
    out_dir = resolve_output_dir(pdir, root)

    project_id = pdir.name
    top_cell = design["design"]["top_cell"]
    mdp_file = design.get("signoff", {}).get("mdp", {}).get("file", f"IP62_{project_id}.gds")

    sub_path = pdir / "submission.json"
    if not sub_path.is_file():
        raise RuntimeError(f"Missing submission.json in {pdir}")
    sub: dict[str, Any] = json.loads(sub_path.read_text(encoding="utf-8"))
    source_url = str((sub.get("source") or {}).get("url") or "").strip()
    m = GITHUB_RUN_URL_RE.fullmatch(source_url)
    if not m:
        raise RuntimeError(f"Invalid GitHub Actions Run URL in submission.json: '{source_url}'")
    owner, repo, run_id = m.group(1), m.group(2), m.group(3)

    token = (os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or "").strip()
    if not token:
        raise RuntimeError("GH_TOKEN or GITHUB_TOKEN is required to download GitHub Actions artifacts")

    work_dir = out_dir / "work" / "custom_gds_signoff"
    gds_dir = out_dir / "gds"
    rpts_dir = out_dir / "reports"
    logs_dir = out_dir / "logs"
    for d in (work_dir, gds_dir, rpts_dir, logs_dir):
        d.mkdir(parents=True, exist_ok=True)

    print(f"=== [1/4] Fetching GitHub Actions Artifacts ({owner}/{repo} run {run_id}) ===", flush=True)
    artifacts_data = github_get_json(
        f"https://api.github.com/repos/{owner}/{repo}/actions/runs/{run_id}/artifacts?per_page=100",
        token,
    )
    artifacts = {
        str(a.get("name", "")): a
        for a in artifacts_data.get("artifacts", [])
        if not a.get("expired", False)
    }

    if "GDSII_MDP" not in artifacts:
        raise RuntimeError(
            f"Required artifact 'GDSII_MDP' not found (or expired) in {owner}/{repo} actions run {run_id}. "
            f"Available: {sorted(artifacts.keys())}"
        )

    mdp_art = artifacts["GDSII_MDP"]
    mdp_zip = work_dir / "GDSII_MDP.zip"
    download_artifact_zip(
        f"https://api.github.com/repos/{owner}/{repo}/actions/artifacts/{mdp_art['id']}/zip",
        token,
        mdp_zip,
    )
    mdp_files = safe_extract_zip(mdp_zip, work_dir / "unpacked_mdp")
    raw_mdp_gds = find_single_gds(mdp_files, "GDSII_MDP")

    klayout = find_klayout()
    p_sig = pdk.get("signoff", {})
    geom_cfg = pdk.get("geometry", {})
    die_cfg = pdk.get("die", {})
    max_w = float(geom_cfg.get("die_width_um", die_cfg.get("width_um", 2500.0)))
    max_h = float(geom_cfg.get("die_height_um", die_cfg.get("height_um", 2500.0)))

    print(f"=== [2/4] Top-Cell Canonicalization ({top_cell}) & Die Geometry Check ===", flush=True)
    dst_mdp = gds_dir / mdp_file
    orig_top_cell = rename_top_cell_and_check_bbox(
        klayout=klayout,
        src_gds=raw_mdp_gds,
        dst_gds=dst_mdp,
        target_top_cell=top_cell,
        max_width_um=max_w,
        max_height_um=max_h,
        work_dir=work_dir,
        log_path=logs_dir / "rename_mdp.log",
    )

    print("=== [3/4] Clean-Room KLayout IP62 Mask DRC ===", flush=True)
    ip62_rpt = rpts_dir / "ip62_drc.lyrdb"
    run_cmd(
        [
            klayout, "-b", "-r", str(root / p_sig["ip62_deck"]),
            "-rd", f"input={dst_mdp}",
            "-rd", f"top_cell={top_cell}",
            "-rd", f"report={ip62_rpt}",
        ],
        logs_dir / "ip62_drc.log",
    )
    ip62_err = (
        ip62_rpt.read_text(encoding="utf-8", errors="replace").count("<visited>false</visited>")
        if ip62_rpt.is_file()
        else -1
    )
    if ip62_err != 0:
        raise RuntimeError(f"Clean-Room IP62 Mask DRC failed with {ip62_err} violation(s)")

    precheck_status = "SKIPPED_NO_DRAWING_ARTIFACT"
    if "GDSII_drawing" in artifacts:
        print("=== [4/4] Optional GDSII_drawing MPW Precheck (incl. FILL1=0) ===", flush=True)
        drw_art = artifacts["GDSII_drawing"]
        drw_zip = work_dir / "GDSII_drawing.zip"
        download_artifact_zip(
            f"https://api.github.com/repos/{owner}/{repo}/actions/artifacts/{drw_art['id']}/zip",
            token,
            drw_zip,
        )
        drw_files = safe_extract_zip(drw_zip, work_dir / "unpacked_drawing")
        raw_drw_gds = find_single_gds(drw_files, "GDSII_drawing")
        dst_drw = gds_dir / f"{top_cell}.gds"
        rename_top_cell_and_check_bbox(
            klayout=klayout,
            src_gds=raw_drw_gds,
            dst_gds=dst_drw,
            target_top_cell=top_cell,
            max_width_um=max_w,
            max_height_um=max_h,
            work_dir=work_dir,
            log_path=logs_dir / "rename_drawing.log",
        )
        rel_proj = str(pdir.relative_to(root))
        pre_out = run_cmd(
            [
                klayout, "-b", "-r", str(root / "platform/scripts/pre_check.py"),
                "-rd", f"project={rel_proj}",
                "-rd", f"input={dst_drw}",
                "-rd", f"top_cell={top_cell}",
            ],
            logs_dir / "precheck.log",
        )
        if "PRECHECK PASS" not in pre_out:
            raise RuntimeError("MPW Precheck on GDSII_drawing failed")
        precheck_status = "PASS"
    else:
        print("=== [4/4] GDSII_drawing artifact not present; IP62 MDP verification complete ===", flush=True)

    result = {
        "schema_version": 1,
        "submission_mode": "custom_url",
        "verified_at_utc": datetime.now(timezone.utc).isoformat(),
        "project_id": project_id,
        "top_cell": top_cell,
        "original_top_cell": orig_top_cell,
        "source_url": source_url,
        "source_repo": f"{owner}/{repo}",
        "source_run_id": run_id,
        "overall_status": "PASS",
        "checks": {
            "artifact_download": "PASS",
            "top_cell_rename_bbox": "PASS",
            "mdp_ip62": "PASS",
            "drawing_precheck": precheck_status,
        },
        "digests": {
            "mdp_gds_sha256": sha256_file(dst_mdp),
        },
    }
    out_json = rpts_dir / "custom_gds_signoff.json"
    out_json.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    print(f"CUSTOM GDSII CLEAN-ROOM SIGN-OFF PASS [{project_id}]", flush=True)


if __name__ == "__main__":
    main()
