#!/usr/bin/env python3
"""
MPW Submission Packager for OpenSUSI Aggregation Site (OpenSUSI_AI_MPW_TR2027_TEST).
1. Bundles signed-off GDSII, LVS netlist, MDP GDSII, reports, and design.yaml
   into output/<project_id>/package/<top_cell>_mpw_bundle.tar.gz.
2. Writes lightweight designs/<project_id>/submission.json (SHA256 digests +
   GCS URI pointer) for Git tracking and shuttle assembly verification.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tarfile
from datetime import datetime, timezone
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from config_loader import load_design_and_pdk, load_shuttle, load_yaml, repo_root, resolve_output_dir


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", default=None)
    parser.add_argument("--gcs-uri", default=os.environ.get("SUBMISSION_GCS_URI", ""))
    args = parser.parse_args()

    root = repo_root()
    shuttle = load_shuttle(root)
    tools_manifest = load_yaml(root / "tools/versions.yaml")
    design, pdk, pdir = load_design_and_pdk(args.project, root)
    out_dir = resolve_output_dir(pdir, root)

    top_cell = design["design"]["top_cell"]
    mdp_file = design.get("signoff", {}).get("mdp", {}).get("file", "")
    summary_path = out_dir / "reports/summary.json"
    if not summary_path.is_file():
        print(f"ERROR: {summary_path} not found. Run platform/flow/run_all.sh first.", file=sys.stderr)
        sys.exit(1)

    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    if summary.get("overall_status") != "PASS":
        print(f"ERROR: Cannot package failed sign-off (overall_status={summary.get('overall_status')})", file=sys.stderr)
        sys.exit(1)

    pkg_dir = out_dir / "package"
    pkg_dir.mkdir(parents=True, exist_ok=True)

    # (archive_rel_path, source_path)
    candidates: list[tuple[str, Path]] = [
        ("design.yaml", pdir / "design.yaml"),
        (design["design"]["constraints"]["pin_order"], pdir / design["design"]["constraints"]["pin_order"]),
        (design["design"]["constraints"]["sdc"], pdir / design["design"]["constraints"]["sdc"]),
        ("docs/design-spec.md", pdir / "docs/design-spec.md"),
        (f"gds/{top_cell}.gds", out_dir / f"gds/{top_cell}.gds"),
        (f"gds/{top_cell}.cir", out_dir / f"gds/{top_cell}.cir"),
        (f"gds/{top_cell}.extracted", out_dir / f"gds/{top_cell}.extracted"),
        ("reports/summary.json", out_dir / "reports/summary.json"),
        ("reports/drc.lyrdb", out_dir / "reports/drc.lyrdb"),
        ("reports/lvs.lvsdb", out_dir / "reports/lvs.lvsdb"),
        ("reports/sta.rpt", out_dir / "reports/sta.rpt"),
    ]
    if mdp_file:
        candidates.append((f"gds/{mdp_file}", out_dir / f"gds/{mdp_file}"))
        candidates.append(("reports/ip62_drc.lyrdb", out_dir / "reports/ip62_drc.lyrdb"))

    included = []
    sha_by_name: dict[str, str] = {}
    for arc_rel, fp in candidates:
        if fp.is_file():
            digest = sha256_file(fp)
            sha_by_name[arc_rel] = digest
            included.append({
                "path": arc_rel,
                "bytes": fp.stat().st_size,
                "sha256": digest,
            })

    manifest = {
        "schema_version": 1,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "shuttle_id": shuttle["shuttle"]["id"],
        "project": design["project"],
        "pdk": {
            "name": pdk["name"],
            "display_name": pdk.get("display_name", pdk["name"]),
        },
        "design": {
            "top_module": design["design"]["top_module"],
            "top_cell": top_cell,
        },
        "tools_version_tag": tools_manifest.get("container", {}).get("tag", ""),
        "signoff_status": summary.get("overall_status"),
        "checks": summary.get("checks", {}),
        "metrics": summary.get("metrics", {}),
        "artifacts": included,
    }

    manifest_path = pkg_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    bundle_path = pkg_dir / f"{top_cell}_mpw_bundle.tar.gz"
    with tarfile.open(bundle_path, "w:gz") as tar:
        tar.add(manifest_path, arcname=f"{top_cell}/manifest.json")
        for arc_rel, fp in candidates:
            if fp.is_file():
                tar.add(fp, arcname=f"{top_cell}/{arc_rel}")

    bundle_sha = sha256_file(bundle_path)

    # Lightweight Git-tracked submission pointer (zero heavy binaries in Git)
    gds_rel = f"gds/{top_cell}.gds"
    cir_rel = f"gds/{top_cell}.cir"
    mdp_rel = f"gds/{mdp_file}" if mdp_file else ""
    submission = {
        "schema_version": 1,
        "generated_at_utc": manifest["generated_at_utc"],
        "shuttle_id": shuttle["shuttle"]["id"],
        "project_id": pdir.name,
        "top_module": design["design"]["top_module"],
        "top_cell": top_cell,
        "pdk": pdk["name"],
        "signoff_status": "PASS",
        "gcs_uri": args.gcs_uri or f"{shuttle['gcp']['submissions_bucket']}/{shuttle['shuttle']['id']}/{pdir.name}/local",
        "artifacts": {
            "gds": {"filename": f"{top_cell}.gds", "sha256": sha_by_name.get(gds_rel, "")},
            "spice": {"filename": f"{top_cell}.cir", "sha256": sha_by_name.get(cir_rel, "")},
            "mdp_gds": {"filename": mdp_file, "sha256": sha_by_name.get(mdp_rel, "")} if mdp_file else None,
            "bundle": {"filename": bundle_path.name, "sha256": bundle_sha},
        },
        "tools_version": {
            "container_tag": tools_manifest.get("container", {}).get("tag", ""),
            "container_digest": tools_manifest.get("container", {}).get("digest", ""),
        },
    }
    sub_path = pdir / "submission.json"
    sub_path.write_text(json.dumps(submission, indent=2) + "\n", encoding="utf-8")

    print(f"PACKAGED: {bundle_path} ({bundle_path.stat().st_size} bytes, {len(included)} artifacts)")
    print(f"SUBMISSION: {sub_path}")


if __name__ == "__main__":
    main()
