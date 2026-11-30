#!/usr/bin/env python3
"""
KLayout MPW Shuttle Reticle Assembler for OpenSUSI/TR-1um_MPW_2027TEST.
Reads shuttle/shuttle.yaml and shuttle/allocation.yaml, verifies each merged
project's GDSII SHA256 against designs/<project_id>/submission.json, places
all dies onto the shuttle grid, and outputs:
  - output/shuttle/<shuttle_top_cell>.gds
  - output/shuttle/shuttle_manifest.json

Run with:
  klayout -b -r platform/scripts/assemble_shuttle.py
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import pya

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parent.parent
sys.path.insert(0, str(SCRIPT_DIR))

from config_loader import load_design_and_pdk, load_shuttle, load_yaml


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    shuttle = load_shuttle(ROOT)
    alloc = load_yaml(ROOT / "shuttle/allocation.yaml")
    reticle = shuttle["reticle"]

    shuttle_top = shuttle["shuttle"]["top_cell"]
    pitch_x_nm = int(round(float(reticle["slot_pitch_x_um"]) * 1000))
    pitch_y_nm = int(round(float(reticle["slot_pitch_y_um"]) * 1000))
    die_w_nm = int(round(float(reticle["die_width_um"]) * 1000))
    die_h_nm = int(round(float(reticle["die_height_um"]) * 1000))

    gds_root = Path(globals().get("gds_root") or os.environ.get("SHUTTLE_GDS_ROOT") or str(ROOT / "output"))
    out_dir = ROOT / "output/shuttle"
    out_dir.mkdir(parents=True, exist_ok=True)

    lay = pya.Layout()
    lay.dbu = 0.001
    top = lay.create_cell(shuttle_top)
    li_txt = lay.layer(49, 0)

    placed_projects = []
    for slot in alloc.get("slots", []):
        project_id = (slot.get("project_id") or "").strip()
        if not project_id or slot.get("status") != "merged":
            continue

        design, _, pdir = load_design_and_pdk(f"designs/{project_id}", ROOT)
        top_cell = design["design"]["top_cell"]

        # Resolve verified GDSII (local build output or downloaded GCS cache)
        candidates = [
            gds_root / project_id / "gds" / f"{top_cell}.gds",
            gds_root / f"{top_cell}.gds",
        ]
        gds_path = next((c for c in candidates if c.is_file()), None)
        if gds_path is None:
            print(f"ERROR: Verified GDSII for merged project '{project_id}' not found in {candidates}", file=sys.stderr)
            sys.exit(1)

        actual_sha = sha256_file(gds_path)
        sub_path = pdir / "submission.json"
        if sub_path.is_file():
            sub = json.loads(sub_path.read_text(encoding="utf-8"))
            expected_sha = sub.get("artifacts", {}).get("gds", {}).get("sha256", "")
            if expected_sha and expected_sha != actual_sha:
                print(
                    f"ERROR: SHA256 mismatch for {project_id}: expected {expected_sha}, got {actual_sha}",
                    file=sys.stderr,
                )
                sys.exit(1)

        src_lay = pya.Layout()
        src_lay.read(str(gds_path))
        src_top = src_lay.cell(top_cell)
        if src_top is None:
            print(f"ERROR: Cell '{top_cell}' not found in {gds_path}", file=sys.stderr)
            sys.exit(1)

        # Copy full chip hierarchy under a unique slot cell name
        dst_cell = lay.create_cell(top_cell)
        dst_cell.copy_tree(src_top)

        col = int(slot["col"])
        row = int(slot["row"])
        # Center of slot (col, row) in nm
        cx = col * pitch_x_nm + die_w_nm // 2
        cy = row * pitch_y_nm + die_h_nm // 2

        top.insert(pya.CellInstArray(dst_cell.cell_index(), pya.Trans(0, False, cx, cy)))
        top.shapes(li_txt).insert(pya.Text(f"{slot['slot_id']}:{project_id}", pya.Trans(cx, cy)))

        placed_projects.append({
            "slot_id": slot["slot_id"],
            "col": col,
            "row": row,
            "center_um": [cx / 1000.0, cy / 1000.0],
            "project_id": project_id,
            "top_cell": top_cell,
            "gds_sha256": actual_sha,
        })
        print(f"PLACED {slot['slot_id']} ({col},{row}): {project_id} ({top_cell}) at ({cx/1000:.1f}, {cy/1000:.1f}) um")

    if not placed_projects:
        print("ERROR: No merged projects found in shuttle/allocation.yaml to assemble.", file=sys.stderr)
        sys.exit(1)

    out_gds = out_dir / f"{shuttle_top}.gds"
    lay.write(str(out_gds))
    shuttle_sha = sha256_file(out_gds)

    bbox = top.dbbox()
    manifest = {
        "schema_version": 1,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "shuttle_id": shuttle["shuttle"]["id"],
        "shuttle_top_cell": shuttle_top,
        "pdk": shuttle["pdk"]["name"],
        "placed_count": len(placed_projects),
        "max_slots": reticle["max_slots"],
        "bbox_um": [round(bbox.left, 2), round(bbox.bottom, 2), round(bbox.right, 2), round(bbox.top, 2)],
        "shuttle_gds": out_gds.name,
        "shuttle_gds_sha256": shuttle_sha,
        "projects": placed_projects,
    }
    manifest_path = out_dir / "shuttle_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"SHUTTLE ASSEMBLED: {out_gds} ({len(placed_projects)}/{reticle['max_slots']} slots, sha256={shuttle_sha[:12]}...)")


if __name__ == "__main__":
    main()
