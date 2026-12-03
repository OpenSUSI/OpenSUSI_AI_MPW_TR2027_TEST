#!/usr/bin/env python3
"""
Pattern B Pre-built Bundle Importer for OpenSUSI Aggregation Site (OpenSUSI_AI_MPW_TR2027_TEST).

Parses a structured GitHub Issue Form (`submit-template-bundle.yml`), downloads and
cryptographically verifies `<top_cell>_mpw_bundle.tar.gz`, stages binary artifacts into
`output/<project_id>/`, and writes ONLY lightweight text design files + Pattern B
`submission.json` into `designs/<project_id>/` (100% compliant with `check_pr_policy.py`).

Usage:
  python3 platform/scripts/import_bundle.py \
      --issue-number 15 --github-user alice --issue-body-file /tmp/issue.md \
      --output-json /tmp/import_meta.json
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
import tarfile
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from config_loader import load_shuttle, load_yaml, repo_root

MAX_BUNDLE_BYTES = 100 * 1024 * 1024  # 100 MiB
ALLOWED_TEXT_EXTS = {
    ".v", ".sv", ".vh", ".svh", ".sdc", ".cfg", ".md", ".txt", ".yaml", ".yml", ".json",
}
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
PROJECT_ID_RE = re.compile(r"^[a-z][a-z0-9_]{2,23}$")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_issue_form(body: str) -> dict[str, str]:
    """Parse GitHub Issue Form markdown sections ('### Heading\\n\\nValue')."""
    sections: dict[str, str] = {}
    current_key: str | None = None
    buf: list[str] = []

    for line in body.splitlines():
        m = re.match(r"^###\s+(.+?)\s*$", line)
        if m:
            if current_key is not None:
                sections[current_key] = "\n".join(buf).strip()
            current_key = m.group(1).strip().lower()
            buf = []
        else:
            buf.append(line)
    if current_key is not None:
        sections[current_key] = "\n".join(buf).strip()

    def pick(*keys: str, default: str = "") -> str:
        for k in keys:
            for sk, sv in sections.items():
                if k in sk:
                    val = sv.strip().strip("`")
                    if val and val != "_No response_":
                        return val
        return default

    return {
        "project_id": pick("project id", "project_id"),
        "bundle_url": pick("bundle url", "bundle_url"),
        "bundle_sha256": pick("bundle sha256", "bundle_sha256"),
        "source_repo": pick("source repository", "source repo", "source_repo"),
        "source_ref": pick("source ref", "release tag", "source_ref"),
        "slot_size": pick("slot size", "slot_size", default="1x1"),
        "notes": pick("notes", "additional notes", default=""),
    }


def download_bundle_https(url: str, dst: Path) -> None:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValueError(f"bundle_url must be a valid https:// URL, got: {url}")
    cmd = [
        "curl",
        "-fsSL",
        "--proto", "=https",
        "--max-redirs", "5",
        "--max-filesize", str(MAX_BUNDLE_BYTES),
        "--connect-timeout", "30",
        "--max-time", "180",
        "-o", str(dst),
        url,
    ]
    subprocess.check_call(cmd)
    if not dst.is_file() or dst.stat().st_size == 0:
        raise RuntimeError(f"Downloaded bundle is missing or empty: {dst}")
    if dst.stat().st_size > MAX_BUNDLE_BYTES:
        raise RuntimeError(f"Bundle exceeds 100 MiB limit: {dst.stat().st_size} bytes")


def safe_extract_tar(bundle_path: Path, unpack_dir: Path) -> None:
    if unpack_dir.exists():
        shutil.rmtree(unpack_dir)
    unpack_dir.mkdir(parents=True, exist_ok=True)
    root_resolved = unpack_dir.resolve()

    with tarfile.open(bundle_path, "r:gz") as tar:
        total_bytes = 0
        members = tar.getmembers()
        for m in members:
            if m.issym() or m.islnk() or m.isdev() or m.isfifo():
                raise RuntimeError(f"Forbidden tar member type (symlink/hardlink/dev/fifo): {m.name}")
            if m.name.startswith("/") or ".." in Path(m.name).parts:
                raise RuntimeError(f"Path traversal rejected in tar member: {m.name}")
            target = (unpack_dir / m.name).resolve()
            if not target.is_relative_to(root_resolved):
                raise RuntimeError(f"Escaped target directory in tar member: {m.name}")
            total_bytes += max(0, int(m.size))
            if total_bytes > MAX_BUNDLE_BYTES * 4:
                raise RuntimeError("Unpacked bundle exceeds maximum allowed extracted size (400 MiB)")
        tar.extractall(unpack_dir)


def copy_text_tree(src_dir: Path, dst_dir: Path) -> list[str]:
    copied: list[str] = []
    if not src_dir.is_dir():
        return copied
    for src_file in sorted(src_dir.rglob("*")):
        if not src_file.is_file():
            continue
        if src_file.suffix.lower() not in ALLOWED_TEXT_EXTS:
            continue
        rel = src_file.relative_to(src_dir)
        dst_file = dst_dir / rel
        dst_file.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_file, dst_file)
        copied.append(str(rel))
    return copied


def main() -> None:
    parser = argparse.ArgumentParser(description="Import Pattern B Pre-built MPW Bundle from GitHub Issue")
    parser.add_argument("--issue-number", type=int, required=True)
    parser.add_argument("--github-user", required=True)
    parser.add_argument("--issue-body-file", default="", help="Path to Issue Form markdown body")
    parser.add_argument("--project-id", default="", help="Override project_id")
    parser.add_argument("--bundle-url", default="", help="Override https:// bundle URL")
    parser.add_argument("--bundle-file", default="", help="Local bundle .tar.gz path (for offline testing)")
    parser.add_argument("--bundle-sha256", default="", help="Override expected bundle SHA256")
    parser.add_argument("--source-repo", default="", help="Override source repository URL")
    parser.add_argument("--source-ref", default="", help="Override source release tag or commit SHA")
    parser.add_argument("--gcs-uri", default="", help="Optional staged GCS URI prefix")
    parser.add_argument("--allow-existing", action="store_true", help="Allow updating an existing designs/<id>/")
    parser.add_argument("--dry-run", action="store_true", help="Parse Issue metadata only without downloading")
    parser.add_argument("--output-json", default="", help="Write import metadata JSON to this path")
    args = parser.parse_args()

    root = repo_root()
    shuttle = load_shuttle(root)
    shuttle_id = shuttle["shuttle"]["id"]
    shuttle_pdk = shuttle["pdk"]["name"]

    parsed = parse_issue_form(Path(args.issue_body_file).read_text(encoding="utf-8")) if args.issue_body_file else {}
    project_id = (args.project_id or parsed.get("project_id", "")).strip().lower()
    bundle_url = (args.bundle_url or parsed.get("bundle_url", "")).strip()
    expected_bundle_sha = (args.bundle_sha256 or parsed.get("bundle_sha256", "")).strip().lower()
    source_repo = (args.source_repo or parsed.get("source_repo", "")).strip()
    source_ref = (args.source_ref or parsed.get("source_ref", "")).strip()
    slot_size = (parsed.get("slot_size") or "1x1").strip()

    if not PROJECT_ID_RE.fullmatch(project_id):
        print(f"ERROR: Invalid project_id '{project_id}'. Must match ^[a-z][a-z0-9_]{{2,23}}$.", file=sys.stderr)
        sys.exit(1)
    if not HEX64_RE.fullmatch(expected_bundle_sha):
        print(f"ERROR: Invalid bundle_sha256 '{expected_bundle_sha}'. Must be 64 lowercase hex chars.", file=sys.stderr)
        sys.exit(1)
    if not args.bundle_file and not bundle_url.startswith("https://"):
        print(f"ERROR: bundle_url must start with https://, got '{bundle_url}'.", file=sys.stderr)
        sys.exit(1)

    top_cell = f"tr_1um_{project_id}"
    branch_name = f"submit/issue-{args.issue_number}-{project_id}"
    pdir = root / "designs" / project_id

    if args.dry_run:
        meta = {
            "project_id": project_id,
            "project_dir": f"designs/{project_id}",
            "branch_name": branch_name,
            "top_cell": top_cell,
            "bundle_url": bundle_url,
            "bundle_sha256": expected_bundle_sha,
            "source_repo": source_repo,
            "source_ref": source_ref,
            "slot_size": slot_size,
        }
        if args.output_json:
            Path(args.output_json).write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(meta, indent=2))
        return

    if pdir.exists() and not args.allow_existing:
        print(f"ERROR: Project directory already exists: designs/{project_id}", file=sys.stderr)
        sys.exit(1)

    out_dir = root / "output" / project_id
    work_dir = out_dir / "work" / "import_bundle"
    stage_gds = out_dir / "gds"
    stage_pkg = out_dir / "package"
    for d in (work_dir, stage_gds, stage_pkg):
        d.mkdir(parents=True, exist_ok=True)

    bundle_name = f"{top_cell}_mpw_bundle.tar.gz"
    bundle_local = stage_pkg / bundle_name
    if args.bundle_file:
        src_bf = Path(args.bundle_file).resolve()
        if not src_bf.is_file():
            raise FileNotFoundError(f"Local bundle file not found: {src_bf}")
        shutil.copy2(src_bf, bundle_local)
    else:
        print(f"Downloading Pattern B bundle from {bundle_url} ...", flush=True)
        download_bundle_https(bundle_url, bundle_local)

    actual_bundle_sha = sha256_file(bundle_local)
    if actual_bundle_sha != expected_bundle_sha:
        raise RuntimeError(
            f"Bundle SHA256 mismatch!\n  Expected: {expected_bundle_sha}\n  Actual  : {actual_bundle_sha}"
        )
    print(f"OK: Bundle SHA256 verified ({actual_bundle_sha})", flush=True)

    unpack_dir = work_dir / "unpacked"
    safe_extract_tar(bundle_local, unpack_dir)

    bundle_root = unpack_dir / top_cell
    if not bundle_root.is_dir():
        raise RuntimeError(f"Bundle archive must contain top-level directory '{top_cell}/'")

    # 1. Verify internal manifest.json & all listed artifact SHA256 digests
    manifest_path = bundle_root / "manifest.json"
    if not manifest_path.is_file():
        raise RuntimeError("Missing required manifest.json inside bundle")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for item in manifest.get("artifacts", []):
        rel_p = str(item.get("path", ""))
        fp = bundle_root / rel_p
        if not fp.is_file():
            raise RuntimeError(f"Manifest artifact missing from bundle: {rel_p}")
        got = sha256_file(fp)
        if got != item.get("sha256"):
            raise RuntimeError(f"Manifest SHA256 mismatch for {rel_p}: expected {item.get('sha256')}, got {got}")
    print(f"OK: Verified {len(manifest.get('artifacts', []))} internal manifest artifact SHA256 digests.", flush=True)

    # 2. Validate design.yaml policy alignment
    b_design_path = bundle_root / "design.yaml"
    if not b_design_path.is_file():
        raise RuntimeError("Missing required design.yaml inside bundle")
    b_design = load_yaml(b_design_path)
    if b_design.get("project", {}).get("name") != project_id:
        raise RuntimeError(
            f"Bundle design.yaml project.name '{b_design.get('project', {}).get('name')}' != Issue project_id '{project_id}'"
        )
    if b_design.get("design", {}).get("top_cell") != top_cell:
        raise RuntimeError(
            f"Bundle design.yaml design.top_cell '{b_design.get('design', {}).get('top_cell')}' != '{top_cell}'"
        )
    if b_design.get("pdk", {}).get("name") != shuttle_pdk:
        raise RuntimeError(
            f"Bundle design.yaml pdk.name '{b_design.get('pdk', {}).get('name')}' != shuttle PDK '{shuttle_pdk}'"
        )
    mdp_file = b_design.get("signoff", {}).get("mdp", {}).get("file", f"IP62_{project_id}.gds")
    expected_mdp = f"IP62_{project_id}.gds"
    if mdp_file != expected_mdp:
        raise RuntimeError(f"Bundle signoff.mdp.file '{mdp_file}' must equal '{expected_mdp}'")
    lvs_enabled = bool(b_design.get("signoff", {}).get("lvs", {}).get("enabled", True))

    # 3. Validate required GDS / SPICE / MDP / summary.json artifacts inside bundle
    src_gds = bundle_root / "gds" / f"{top_cell}.gds"
    src_cir = bundle_root / "gds" / f"{top_cell}.cir"
    src_mdp = bundle_root / "gds" / mdp_file
    src_summary = bundle_root / "reports" / "summary.json"
    src_spec = bundle_root / "docs" / "design-spec.md"

    for label, fp in [
        ("full-chip GDS", src_gds),
        ("IP62 MDP GDS", src_mdp),
        ("reports/summary.json", src_summary),
        ("docs/design-spec.md", src_spec),
    ]:
        if not fp.is_file():
            raise RuntimeError(f"Missing required {label} in bundle: {fp.relative_to(bundle_root)}")
    if lvs_enabled and not src_cir.is_file():
        raise RuntimeError(f"Missing required LVS SPICE in bundle: gds/{top_cell}.cir")

    summary = json.loads(src_summary.read_text(encoding="utf-8"))
    if summary.get("overall_status") != "PASS":
        raise RuntimeError(f"Bundle reports/summary.json overall_status is '{summary.get('overall_status')}' (expected PASS)")
    checks = summary.get("checks") or {}
    for gate in (["precheck", "drc", "mdp_ip62"] + (["lvs"] if lvs_enabled else [])):
        if checks.get(gate) != "PASS":
            raise RuntimeError(f"Bundle summary.json mandatory gate '{gate}' is '{checks.get(gate)}' (expected PASS)")

    # Cross-check bundle internal submission.json if present
    b_sub: dict[str, Any] = {}
    b_sub_path = bundle_root / "submission.json"
    if b_sub_path.is_file():
        b_sub = json.loads(b_sub_path.read_text(encoding="utf-8"))

    gds_sha = sha256_file(src_gds)
    cir_sha = sha256_file(src_cir) if src_cir.is_file() else ""
    mdp_sha = sha256_file(src_mdp)
    summary_sha = sha256_file(src_summary)

    # 4. Stage heavy binaries into output/<project_id>/gds/ (never committed to Git)
    shutil.copy2(src_gds, stage_gds / src_gds.name)
    if src_cir.is_file():
        shutil.copy2(src_cir, stage_gds / src_cir.name)
    shutil.copy2(src_mdp, stage_gds / src_mdp.name)

    # 5. Populate ONLY lightweight text files into designs/<project_id>/
    if pdir.exists():
        shutil.rmtree(pdir)
    for sub_d in ("docs", "reports"):
        (pdir / sub_d).mkdir(parents=True, exist_ok=True)

    # Normalize pdk.profile path to Aggregation Site convention while preserving all comments/values
    raw_design_yaml = b_design_path.read_text(encoding="utf-8")
    norm_design_yaml = raw_design_yaml.replace('profile: "pdk/profiles/', 'profile: "platform/pdk/profiles/')
    norm_design_yaml = norm_design_yaml.replace("profile: 'pdk/profiles/", "profile: 'platform/pdk/profiles/")
    if "github_user:" not in norm_design_yaml:
        norm_design_yaml = re.sub(
            r"(^project:\s*$)",
            f'\\1\n  github_user: "{args.github_user}"\n  issue_number: {args.issue_number}',
            norm_design_yaml,
            count=1,
            flags=re.MULTILINE,
        )
    (pdir / "design.yaml").write_text(norm_design_yaml, encoding="utf-8")
    shutil.copy2(src_spec, pdir / "docs/design-spec.md")
    shutil.copy2(src_summary, pdir / "reports/summary.json")

    copy_text_tree(bundle_root / "rtl", pdir / "rtl")
    copy_text_tree(bundle_root / "constraints", pdir / "constraints")
    copy_text_tree(bundle_root / "verification", pdir / "verification")

    # 6. Write canonical Pattern B submission.json
    b_src = b_sub.get("source") if isinstance(b_sub.get("source"), dict) else {}
    b_tools = b_sub.get("tools_version") if isinstance(b_sub.get("tools_version"), dict) else {}
    versions_cfg = load_yaml(root / "tools/versions.yaml")

    submission: dict[str, Any] = {
        "schema_version": 1,
        "submission_mode": "prebuilt_bundle",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "shuttle_id": shuttle_id,
        "project_id": project_id,
        "top_module": b_design.get("design", {}).get("top_module", "top"),
        "top_cell": top_cell,
        "pdk": shuttle_pdk,
        "signoff_status": "PASS",
        "gcs_uri": args.gcs_uri.strip() or b_sub.get("gcs_uri", ""),
        "source": {
            "repository": source_repo or b_src.get("repository", ""),
            "commit_sha": b_src.get("commit_sha", ""),
            "release_tag": source_ref or b_src.get("release_tag", ""),
            "bundle_url": bundle_url or b_src.get("bundle_url", ""),
        },
        "artifacts": {
            "gds": {"filename": src_gds.name, "sha256": gds_sha},
            "mdp_gds": {"filename": src_mdp.name, "sha256": mdp_sha},
            "bundle": {"filename": bundle_name, "sha256": actual_bundle_sha},
            "summary": {"filename": "summary.json", "sha256": summary_sha},
        },
        "tools_version": {
            "container_tag": b_tools.get("container_tag") or versions_cfg.get("container", {}).get("tag", "v0.4.0"),
            "container_digest": b_tools.get("container_digest") or versions_cfg.get("container", {}).get("digest", ""),
            "pdk_commit": b_tools.get("pdk_commit") or versions_cfg.get("pdk", {}).get("commit", ""),
        },
    }
    if src_cir.is_file():
        submission["artifacts"]["spice"] = {"filename": src_cir.name, "sha256": cir_sha}

    (pdir / "submission.json").write_text(json.dumps(submission, indent=2) + "\n", encoding="utf-8")
    shutil.copy2(pdir / "submission.json", stage_pkg / "submission.json")

    meta = {
        "project_id": project_id,
        "project_dir": f"designs/{project_id}",
        "branch_name": branch_name,
        "top_cell": top_cell,
        "bundle_filename": bundle_name,
        "bundle_sha256": actual_bundle_sha,
        "gds_sha256": gds_sha,
        "mdp_gds_sha256": mdp_sha,
        "spice_sha256": cir_sha,
        "source_repo": submission["source"]["repository"],
        "source_ref": submission["source"]["release_tag"],
        "bundle_url": submission["source"]["bundle_url"],
    }
    if args.output_json:
        Path(args.output_json).write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(meta, indent=2))
    print(f"PATTERN B BUNDLE IMPORT COMPLETE: designs/{project_id}/", flush=True)


if __name__ == "__main__":
    main()
