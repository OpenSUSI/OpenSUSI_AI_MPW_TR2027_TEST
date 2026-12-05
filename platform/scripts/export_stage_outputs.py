#!/usr/bin/env python3
"""
Export lightweight per-stage design artifacts into `designs/<project_id>/` and
generate `designs/<project_id>/gds/README.md` with 1-click GitHub Release direct
download links for heavy GDSII binaries (Drawing GDSII & IP62 Mask GDSII).

Exported layout under `designs/<project_id>/`:
  - `netlist/<top_module>_gl.v`   (Stage 2 Mapping: bus-port gate-level Verilog)
  - `netlist/<top_module>_syn.v`  (Stage 2 Mapping: split-net Verilog for PnR/LVS)
  - `spice/<top_cell>.cir`        (Stage 4 GDSII: hierarchical LVS SPICE netlist)
  - `gds/README.md`               (Direct Release links + sizes + SHA256 digests)

Usage:
  # After Stage 5 Sign-Off Verification (reads output/<project_id>/)
  python3 platform/scripts/export_stage_outputs.py \\
      --project designs/<project_id> \\
      --run-url https://github.com/<owner>/<repo>/actions/runs/<run_id>

  # During 01c-promote-order.yml (renaming designs/<old_slug> -> designs/<order_id>)
  python3 platform/scripts/export_stage_outputs.py \\
      --project designs/<order_id> \\
      --promote-from-slug <old_slug>
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from config_loader import load_design_and_pdk, repo_root, resolve_output_dir

DEFAULT_REPO = "OpenSUSI/OpenSUSI_AI_MPW_TR2027_TEST"
DEFAULT_RELEASE_TAG = "aggregate-current"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def format_bytes(size: int) -> str:
    if size >= 1024 * 1024:
        return f"{size / (1024 * 1024):.2f} MB"
    if size >= 1024:
        return f"{size / 1024:.1f} KB"
    return f"{size} B"


def load_submission(pdir: Path) -> dict[str, Any]:
    sub_path = pdir / "submission.json"
    if not sub_path.is_file():
        return {}
    try:
        data = json.loads(sub_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def export_from_output(
    pdir: Path,
    out_dir: Path,
    top_module: str,
    top_cell: str,
) -> list[str]:
    copied: list[str] = []

    netlist_candidates = [
        out_dir / "work" / f"{top_module}_gl.v",
        out_dir / "work" / f"{top_module}_syn.v",
    ]
    existing_netlists = [src for src in netlist_candidates if src.is_file()]
    if existing_netlists:
        dst_dir = pdir / "netlist"
        dst_dir.mkdir(parents=True, exist_ok=True)
        for src in existing_netlists:
            dst = dst_dir / src.name
            shutil.copy2(src, dst)
            copied.append(f"netlist/{src.name}")

    spice_src = out_dir / "gds" / f"{top_cell}.cir"
    if spice_src.is_file():
        dst_dir = pdir / "spice"
        dst_dir.mkdir(parents=True, exist_ok=True)
        dst = dst_dir / spice_src.name
        shutil.copy2(spice_src, dst)
        copied.append(f"spice/{spice_src.name}")

    return copied


def promote_spice_from_slug(
    pdir: Path,
    old_slug: str,
    top_cell: str,
    top_cell_prefix: str,
) -> list[str]:
    updated: list[str] = []
    spice_dir = pdir / "spice"
    if not spice_dir.is_dir():
        return updated

    old_top_cell = f"{top_cell_prefix}{old_slug}" if top_cell_prefix else old_slug
    old_cir = spice_dir / f"{old_top_cell}.cir"
    new_cir = spice_dir / f"{top_cell}.cir"

    if old_cir.is_file() and old_cir != new_cir:
        text = old_cir.read_text(encoding="utf-8")
        renamed = re.sub(rf"\b{re.escape(old_top_cell)}\b", top_cell, text)
        new_cir.write_text(renamed, encoding="utf-8")
        old_cir.unlink()
        updated.append(f"spice/{new_cir.name} (renamed from {old_cir.name})")

    return updated


def gds_metadata(path: Path) -> tuple[str, str]:
    if not path.is_file():
        return "—", "Published on `aggregate-current` after shuttle assembly"
    size_str = format_bytes(path.stat().st_size)
    digest = sha256_file(path)
    return size_str, f"`{digest[:16]}...`"


def render_gds_readme(
    project_id: str,
    top_module: str,
    top_cell: str,
    mdp_file: str,
    pdir: Path,
    out_dir: Path,
    repo: str,
    release_tag: str,
    run_url: str,
    submission: dict[str, Any],
) -> str:
    base_dl = f"https://github.com/{repo}/releases/download/{release_tag}"
    release_page = f"https://github.com/{repo}/releases/tag/{release_tag}"

    drawing_name = f"{top_cell}.gds"
    drawing_url = f"{base_dl}/{drawing_name}"
    mdp_url = f"{base_dl}/{mdp_file}"
    all_url = f"{base_dl}/ALL_GDSII_MDP.gds"

    drawing_size, drawing_sha = gds_metadata(out_dir / "gds" / drawing_name)
    mdp_size, mdp_sha = gds_metadata(out_dir / "gds" / mdp_file)

    sub_mode = str(submission.get("submission_mode") or "rtl_source")

    lines: list[str] = [
        f"# GDSII & Stage Outputs — `{project_id}`",
        "",
        "Heavy binary `.gds` files are kept out of Git history and published directly as",
        f"GitHub Release assets on [`{release_tag}`]({release_page}) by **4. 8x8 Shuttle GDSII Assembly**.",
        "",
        "## Direct GDSII Downloads (GitHub Release)",
        "",
        "| Stage / Artifact | File | Size | SHA256 | Direct Download |",
        "| :--- | :--- | :---: | :--- | :--- |",
    ]

    if sub_mode == "custom_url":
        lines.append(
            f"| **Stage 5 — IP62 Mask GDSII** | `{mdp_file}` | {mdp_size} | {mdp_sha} | [Download `{mdp_file}`]({mdp_url}) |"
        )
        lines.append(
            f"| **Stage 4 — Drawing GDSII** *(if provided)* | `{drawing_name}` | {drawing_size} | {drawing_sha} | [Download `{drawing_name}`]({drawing_url}) |"
        )
    else:
        lines.append(
            f"| **Stage 4 — Drawing GDSII** | `{drawing_name}` | {drawing_size} | {drawing_sha} | [Download `{drawing_name}`]({drawing_url}) |"
        )
        lines.append(
            f"| **Stage 5 — IP62 Mask GDSII** | `{mdp_file}` | {mdp_size} | {mdp_sha} | [Download `{mdp_file}`]({mdp_url}) |"
        )

    lines.append(
        f"| **Shuttle — 8×8 Aggregate GDSII** | `ALL_GDSII_MDP.gds` | — | See Release | [Download `ALL_GDSII_MDP.gds`]({all_url}) |"
    )

    if run_url:
        lines += [
            "",
            f"> [!NOTE]",
            f"> **Pre-Merge Trial Run**: Before this design is merged into `main` and assembled into `{release_tag}`,",
            f"> download the verified GDSII binaries from [GitHub Actions Run Artifacts]({run_url}).",
        ]
    elif sub_mode in ("custom_url", "prebuilt_bundle"):
        src_url = str((submission.get("source") or {}).get("url") or (submission.get("source") or {}).get("bundle_url") or "")
        if src_url:
            lines += [
                "",
                f"- **Submitted Source**: {src_url}",
            ]

    # Link to lightweight text outputs stored in Git alongside this directory
    sibling_rows: list[str] = []
    gl_v = pdir / "netlist" / f"{top_module}_gl.v"
    syn_v = pdir / "netlist" / f"{top_module}_syn.v"
    cir_f = pdir / "spice" / f"{top_cell}.cir"
    sum_f = pdir / "reports" / "summary.json"

    if gl_v.is_file():
        sibling_rows.append(
            f"| **Stage 2 — Mapping (Gate-Level Verilog)** | [`netlist/{gl_v.name}`](../netlist/{gl_v.name}) | {format_bytes(gl_v.stat().st_size)} |"
        )
    if syn_v.is_file():
        sibling_rows.append(
            f"| **Stage 2 — Mapping (Split-Net Verilog)** | [`netlist/{syn_v.name}`](../netlist/{syn_v.name}) | {format_bytes(syn_v.stat().st_size)} |"
        )
    if cir_f.is_file():
        sibling_rows.append(
            f"| **Stage 4 — LVS Reference SPICE** | [`spice/{cir_f.name}`](../spice/{cir_f.name}) | {format_bytes(cir_f.stat().st_size)} |"
        )
    if sum_f.is_file():
        sibling_rows.append(
            f"| **Stage 5 — Sign-Off Telemetry** | [`reports/summary.json`](../reports/summary.json) | {format_bytes(sum_f.stat().st_size)} |"
        )

    if sibling_rows:
        lines += [
            "",
            "## Lightweight Stage Outputs (Stored in Git)",
            "",
            "| Stage / Artifact | File | Size |",
            "| :--- | :--- | :---: |",
            *sibling_rows,
        ]

    lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Export per-stage outputs into designs/<project_id>/")
    parser.add_argument("--project", required=True, help="Project directory (e.g. designs/ord_261203_ctnj3j_01)")
    parser.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", DEFAULT_REPO))
    parser.add_argument("--release-tag", default=DEFAULT_RELEASE_TAG)
    parser.add_argument("--run-url", default="", help="Optional Actions Run URL for pre-merge trial artifacts")
    parser.add_argument("--promote-from-slug", default="", help="Original trial slug when promoting to an order ID")
    args = parser.parse_args()

    root = repo_root()
    design, pdk, pdir = load_design_and_pdk(args.project, root)
    out_dir = resolve_output_dir(pdir, root)

    project_id = pdir.name
    top_module = str(design.get("design", {}).get("top_module", "top"))
    top_cell = str(design.get("design", {}).get("top_cell", f"tr_1um_{project_id}"))
    top_cell_prefix = str(pdk.get("technology", {}).get("top_cell_prefix", "tr_1um_"))
    mdp_file = str(design.get("signoff", {}).get("mdp", {}).get("file", f"IP62_{project_id}.gds"))
    submission = load_submission(pdir)

    actions: list[str] = []
    if args.promote_from_slug:
        actions.extend(promote_spice_from_slug(pdir, args.promote_from_slug, top_cell, top_cell_prefix))
    else:
        actions.extend(export_from_output(pdir, out_dir, top_module, top_cell))

    gds_dir = pdir / "gds"
    gds_dir.mkdir(parents=True, exist_ok=True)
    readme_path = gds_dir / "README.md"
    readme_content = render_gds_readme(
        project_id=project_id,
        top_module=top_module,
        top_cell=top_cell,
        mdp_file=mdp_file,
        pdir=pdir,
        out_dir=out_dir,
        repo=args.repo,
        release_tag=args.release_tag,
        run_url=args.run_url.strip(),
        submission=submission,
    )
    readme_path.write_text(readme_content, encoding="utf-8")
    actions.append("gds/README.md")

    print(f"Exported stage outputs for {project_id}: {', '.join(actions)}")


if __name__ == "__main__":
    main()
