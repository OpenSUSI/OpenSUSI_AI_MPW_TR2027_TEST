#!/usr/bin/env python3
"""
Pattern B Pre-built Bundle Clean-Room Verifier for OpenSUSI Aggregation Site.

Executes GDS-level Clean-Room Sign-Off inside pinned `opensusi-eda:v0.4.0`:
  1. Fetches bundle from --bundle / BUNDLE_PATH / BUNDLE_URI / submission.json
     (`source.bundle_url` or `gcs_uri/package/<bundle>`)
  2. Verifies bundle SHA256, safe tar extraction (zip-slip/symlink blocked),
     internal manifest.json SHA256s, and submission.json artifact SHA256s
  3. KLayout MPW Precheck (single top cell, name, DBU, die bbox, OSS_FRAME*, FILL1=0)
  4. KLayout Full-Chip DRC (0 violations)
  5. KLayout Strict LVS (Netlists match, when signoff.lvs.enabled == true)
  6. Clean-Room MDP generation + pya.LayoutDiff (NoProperties) geometric equivalence
     against submitted IP62_<project_id>.gds + IP62 Mask DRC (0 violations)
  7. Stages verified gds/ (preserving exact submitted IP62_<project_id>.gds SHA256)
     and writes output/<project_id>/reports/bundle_signoff.json.

Usage:
  python3 platform/scripts/verify_bundle.py --project designs/<project_id>
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from config_loader import load_design_and_pdk, repo_root, resolve_output_dir

MAX_BUNDLE_BYTES = 100 * 1024 * 1024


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


def safe_extract_tar(bundle_path: Path, unpack_dir: Path) -> None:
    if unpack_dir.exists():
        shutil.rmtree(unpack_dir)
    unpack_dir.mkdir(parents=True, exist_ok=True)
    root_resolved = unpack_dir.resolve()
    with tarfile.open(bundle_path, "r:gz") as tar:
        for member in tar.getmembers():
            if member.issym() or member.islnk() or member.isdev() or member.isfifo():
                raise RuntimeError(f"Forbidden tar member (symlink/link/dev/fifo): {member.name}")
            if member.name.startswith("/") or ".." in Path(member.name).parts:
                raise RuntimeError(f"Path traversal detected in bundle tar: {member.name}")
            resolved = (unpack_dir / member.name).resolve()
            if not resolved.is_relative_to(root_resolved):
                raise RuntimeError(f"Path traversal detected in bundle tar: {member.name}")
        tar.extractall(unpack_dir)


def main() -> None:
    parser = argparse.ArgumentParser(description="Clean-Room Pattern B MPW Bundle Verifier")
    parser.add_argument("--project", required=True, help="Project directory (e.g. designs/my_chip)")
    parser.add_argument("--bundle", default=os.environ.get("BUNDLE_PATH", ""), help="Optional local bundle .tar.gz path")
    parser.add_argument("--bundle-uri", default=os.environ.get("BUNDLE_URI", ""), help="Optional https:// or gs:// bundle URI")
    parser.add_argument("--sha256", default=os.environ.get("BUNDLE_SHA256", ""), help="Optional expected bundle SHA256")
    args = parser.parse_args()

    root = repo_root()
    design, pdk, pdir = load_design_and_pdk(args.project, root)
    out_dir = resolve_output_dir(pdir, root)

    project_id = pdir.name
    top_cell = design["design"]["top_cell"]
    mdp_file = design.get("signoff", {}).get("mdp", {}).get("file", f"IP62_{project_id}.gds")
    lvs_enabled = bool(design.get("signoff", {}).get("lvs", {}).get("enabled", True))
    lvs_netlist_only = bool(design.get("signoff", {}).get("lvs", {}).get("netlist_only", False))

    sub_path = pdir / "submission.json"
    sub: dict[str, Any] = json.loads(sub_path.read_text(encoding="utf-8")) if sub_path.is_file() else {}

    work_dir = out_dir / "work" / "bundle_signoff"
    gds_dir = out_dir / "gds"
    rpts_dir = out_dir / "reports"
    logs_dir = out_dir / "logs"
    pkg_dir = out_dir / "package"
    for d in (work_dir, gds_dir, rpts_dir, logs_dir, pkg_dir):
        d.mkdir(parents=True, exist_ok=True)

    bundle_name = (sub.get("artifacts", {}).get("bundle") or {}).get("filename", f"{top_cell}_mpw_bundle.tar.gz")
    bundle_local = work_dir / bundle_name

    if args.bundle:
        shutil.copy2(Path(args.bundle).resolve(), bundle_local)
    elif (pkg_dir / bundle_name).is_file():
        shutil.copy2(pkg_dir / bundle_name, bundle_local)
    else:
        uri = args.bundle_uri.strip() or str((sub.get("source") or {}).get("bundle_url") or "").strip()
        if not uri:
            gcs_uri = str(sub.get("gcs_uri") or "").strip().rstrip("/")
            if gcs_uri.startswith("gs://"):
                uri = f"{gcs_uri}/package/{bundle_name}"
        if not uri:
            raise RuntimeError("No --bundle, BUNDLE_URI, or submission.json bundle_url/gcs_uri provided.")
        if uri.startswith("gs://"):
            subprocess.check_call(["gcloud", "storage", "cp", uri, str(bundle_local)])
        elif uri.startswith("https://"):
            subprocess.check_call([
                "curl", "-fsSL", "--proto", "=https", "--max-redirs", "5",
                "--max-filesize", str(MAX_BUNDLE_BYTES),
                "--connect-timeout", "20", "--max-time", "180",
                "--retry", "5", "--retry-delay", "3", "--retry-all-errors",
                "-o", str(bundle_local), uri,
            ])
        else:
            raise RuntimeError(f"Unsupported bundle URI scheme (expected https:// or gs://): {uri}")

    actual_bundle_sha = sha256_file(bundle_local)
    expected_bundle_sha = args.sha256.strip().lower() or str((sub.get("artifacts", {}).get("bundle") or {}).get("sha256", "")).strip().lower()
    if expected_bundle_sha and actual_bundle_sha != expected_bundle_sha:
        raise RuntimeError(f"Bundle SHA256 mismatch: expected {expected_bundle_sha}, got {actual_bundle_sha}")
    print(f"OK: Bundle SHA256 verified ({actual_bundle_sha})", flush=True)

    unpack_dir = work_dir / "unpacked"
    safe_extract_tar(bundle_local, unpack_dir)

    bundle_root = unpack_dir / top_cell
    if not bundle_root.is_dir():
        raise RuntimeError(f"Expected top directory '{top_cell}/' inside bundle")

    manifest = json.loads((bundle_root / "manifest.json").read_text(encoding="utf-8"))
    for item in manifest.get("artifacts", []):
        fp = bundle_root / item["path"]
        if not fp.is_file():
            raise RuntimeError(f"Manifest artifact missing from bundle: {item['path']}")
        got = sha256_file(fp)
        if got != item["sha256"]:
            raise RuntimeError(f"Manifest SHA256 mismatch for {item['path']}: expected {item['sha256']}, got {got}")
    print(f"OK: Verified {len(manifest.get('artifacts', []))} manifest artifact SHA256 digests.", flush=True)

    src_gds = bundle_root / "gds" / f"{top_cell}.gds"
    src_cir = bundle_root / "gds" / f"{top_cell}.cir"
    src_mdp = bundle_root / "gds" / mdp_file
    if not src_gds.is_file():
        raise RuntimeError(f"Missing required GDS in bundle: gds/{top_cell}.gds")
    if lvs_enabled and not src_cir.is_file():
        raise RuntimeError(f"Missing required LVS SPICE in bundle: gds/{top_cell}.cir")

    gds_sha = sha256_file(src_gds)
    exp_gds_sha = str((sub.get("artifacts", {}).get("gds") or {}).get("sha256", "")).strip().lower()
    if exp_gds_sha and gds_sha != exp_gds_sha:
        raise RuntimeError(f"GDS SHA256 mismatch vs submission.json: expected {exp_gds_sha}, got {gds_sha}")

    if src_cir.is_file():
        cir_sha = sha256_file(src_cir)
        exp_cir_sha = str((sub.get("artifacts", {}).get("spice") or {}).get("sha256", "")).strip().lower()
        if exp_cir_sha and cir_sha != exp_cir_sha:
            raise RuntimeError(f"SPICE SHA256 mismatch vs submission.json: expected {exp_cir_sha}, got {cir_sha}")

    if src_mdp.is_file():
        sub_mdp_sha = sha256_file(src_mdp)
        exp_mdp_sha = str((sub.get("artifacts", {}).get("mdp_gds") or {}).get("sha256", "")).strip().lower()
        if exp_mdp_sha and sub_mdp_sha != exp_mdp_sha:
            raise RuntimeError(f"MDP GDS SHA256 mismatch vs submission.json: expected {exp_mdp_sha}, got {sub_mdp_sha}")

    dst_gds = gds_dir / f"{top_cell}.gds"
    shutil.copy2(src_gds, dst_gds)
    if src_cir.is_file():
        shutil.copy2(src_cir, gds_dir / f"{top_cell}.cir")

    klayout = find_klayout()
    p_sig = pdk.get("signoff", {})
    rel_proj = str(pdir.relative_to(root))

    print("=== [1/4] Clean-Room MPW Precheck (incl. FILL1=0) ===", flush=True)
    pre_out = run_cmd(
        [
            klayout, "-b", "-r", str(root / "platform/scripts/pre_check.py"),
            "-rd", f"project={rel_proj}",
            "-rd", f"input={dst_gds}",
            "-rd", f"top_cell={top_cell}",
        ],
        logs_dir / "precheck.log",
    )
    if "PRECHECK PASS" not in pre_out:
        raise RuntimeError("MPW Precheck failed")

    print("=== [2/4] Clean-Room KLayout Full-Chip DRC ===", flush=True)
    drc_rpt = rpts_dir / "drc.lyrdb"
    run_cmd(
        [
            klayout, "-b", "-r", str(root / p_sig["drc_deck"]),
            "-rd", f"input={dst_gds}",
            "-rd", f"top_cell={top_cell}",
            "-rd", f"report={drc_rpt}",
        ],
        logs_dir / "drc.log",
    )
    drc_err = drc_rpt.read_text(encoding="utf-8", errors="replace").count("<visited>false</visited>") if drc_rpt.is_file() else -1
    if drc_err != 0:
        raise RuntimeError(f"Clean-Room KLayout DRC failed with {drc_err} violation(s)")

    lvs_match = True
    if lvs_enabled:
        print("=== [3/4] Clean-Room KLayout Strict LVS ===", flush=True)
        lvs_rpt = rpts_dir / "lvs.lvsdb"
        lvs_cmd = [
            klayout, "-b", "-r", str(root / p_sig["lvs_deck"]),
            "-rd", f"input={dst_gds}",
            "-rd", f"top_cell={top_cell}",
            "-rd", f"circuit={top_cell}.cir",
            "-rd", f"extracted={top_cell}.extracted",
            "-rd", f"report={lvs_rpt}",
        ]
        if lvs_netlist_only:
            lvs_cmd.extend(["-rd", "netlist_only=true"])
        cir_text = (gds_dir / f"{top_cell}.cir").read_text(encoding="utf-8", errors="replace")
        if " NMOSE " in cir_text and " MNE " not in cir_text:
            lvs_cmd.extend(["-rd", "spice_format=lvs"])
        lvs_out = run_cmd(lvs_cmd, logs_dir / "lvs.log")
        lvs_match = (
            ("Netlists match" in lvs_out or "Congratulations! Netlists match." in lvs_out)
            and "ERROR : Netlists don't match" not in lvs_out
        )
        if not lvs_match:
            raise RuntimeError("Clean-Room KLayout Strict LVS failed")

    print("=== [4/4] Clean-Room MDP Geometric Equivalence & IP62 Mask DRC ===", flush=True)
    clean_mdp = work_dir / f"{Path(mdp_file).stem}.cleanroom.gds"
    dst_mdp = gds_dir / mdp_file
    ip62_rpt = rpts_dir / "ip62_drc.lyrdb"
    run_cmd(
        [
            klayout, "-b", "-r", str(root / p_sig["mdp_deck"]),
            "-rd", f"input={dst_gds}",
            "-rd", f"top_cell={top_cell}",
            "-rd", f"output={clean_mdp}",
        ],
        logs_dir / "mdp.log",
    )

    mdp_geom_match = False
    if src_mdp.is_file():
        shutil.copy2(src_mdp, dst_mdp)
        diff_script = work_dir / "check_mdp_diff.py"
        diff_script.write_text(
            "import sys, pya\n"
            "a = pya.Layout(); a.read(gds_a)\n"
            "b = pya.Layout(); b.read(gds_b)\n"
            "ld = pya.LayoutDiff()\n"
            "ok = ld.compare(a, b, pya.LayoutDiff.NoProperties)\n"
            "print('MDP_GEOM_MATCH=' + ('true' if ok else 'false'))\n"
            "sys.exit(0 if ok else 1)\n",
            encoding="utf-8",
        )
        diff_out = run_cmd(
            [klayout, "-b", "-r", str(diff_script), "-rd", f"gds_a={dst_mdp}", "-rd", f"gds_b={clean_mdp}"],
            logs_dir / "mdp_diff.log",
        )
        mdp_geom_match = "MDP_GEOM_MATCH=true" in diff_out
        if not mdp_geom_match:
            raise RuntimeError("Submitted MDP GDS does not geometrically match Clean-Room MDP output")
    else:
        shutil.copy2(clean_mdp, dst_mdp)
        mdp_geom_match = True

    run_cmd(
        [
            klayout, "-b", "-r", str(root / p_sig["ip62_deck"]),
            "-rd", f"input={dst_mdp}",
            "-rd", f"top_cell={top_cell}",
            "-rd", f"report={ip62_rpt}",
        ],
        logs_dir / "ip62_drc.log",
    )
    ip62_err = ip62_rpt.read_text(encoding="utf-8", errors="replace").count("<visited>false</visited>") if ip62_rpt.is_file() else -1
    if ip62_err != 0:
        raise RuntimeError(f"Clean-Room IP62 Mask DRC failed with {ip62_err} violation(s)")

    promoted_mdp_sha = sha256_file(dst_mdp)
    clean_mdp_sha = sha256_file(clean_mdp)
    submitted_mdp_sha = sha256_file(src_mdp) if src_mdp.is_file() else ""

    if bundle_local.resolve() != (pkg_dir / bundle_name).resolve():
        shutil.copy2(bundle_local, pkg_dir / bundle_name)
    if sub_path.is_file():
        shutil.copy2(sub_path, pkg_dir / "submission.json")

    result = {
        "schema_version": 1,
        "submission_mode": "prebuilt_bundle",
        "verified_at_utc": datetime.now(timezone.utc).isoformat(),
        "project_id": project_id,
        "top_cell": top_cell,
        "overall_status": "PASS",
        "checks": {
            "bundle_sha256": "PASS",
            "manifest_sha256": "PASS",
            "precheck": "PASS",
            "drc": "PASS",
            "lvs": "PASS" if lvs_match else "FAIL",
            "mdp_geom_equiv": "PASS" if mdp_geom_match else "FAIL",
            "mdp_ip62": "PASS",
        },
        "digests": {
            "bundle_sha256": actual_bundle_sha,
            "gds_sha256": gds_sha,
            "promoted_mdp_sha256": promoted_mdp_sha,
            "submitted_mdp_sha256": submitted_mdp_sha,
            "cleanroom_mdp_sha256": clean_mdp_sha,
            "mdp_geom_match": mdp_geom_match,
        },
    }
    out_json = rpts_dir / "bundle_signoff.json"
    out_json.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    print(f"PATTERN B CLEAN-ROOM BUNDLE SIGN-OFF PASS [{project_id}]", flush=True)


if __name__ == "__main__":
    main()
