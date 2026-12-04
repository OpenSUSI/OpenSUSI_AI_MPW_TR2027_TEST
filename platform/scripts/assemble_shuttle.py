#!/usr/bin/env python3
"""
Official OpenSUSI TR-1um 8x8 MPW Shuttle Reticle Assembler (OpenSUSI_AI_MPW_TR2027_TEST).
Follows OpenSUSI/OpenSUSI_MPW_TR2026 assembly rules:
  - 8x8 tile grid (2500.0 x 2500.0 um pitch, layout centered at (0, 0))
  - Tile 0 (col=0, row=0): System TEG (IP62_wladek60.gds)
  - Tiles 1..N: Merged user IP62 MDP GDSII (verified by SHA256), wrapped with
    outer-edge-aligned corner logos (left_top, right_top, right_bottom) and
    bottom-left multi-line XY glyph mark (OPENSUSI / 2027-TEST / X{col}-Y{row})
  - Remaining empty tiles: System Fill (GDSII_FILL.gds)
  - Outputs:
      * output/shuttle/ALL_GDSII_MDP.gds
      * shuttle/manifest.json
      * USERS.md
      * USERS.svg (interactive 8x8 clickable shuttle map)

Run with:
  klayout -b -r platform/scripts/assemble_shuttle.py
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from typing import Any

import pya

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parent.parent
sys.path.insert(0, str(SCRIPT_DIR))

from config_loader import load_design_and_pdk, load_shuttle, load_yaml
from shuttle_slots import (
    collect_merged_slots,
    get_max_user_tiles,
    is_dry_run,
    resolve_tile_slots,
)

ASCII_CELL_PREFIX = "ASCII_"
XY_CHAR_SPACE_UM = 1.0
XY_ALLOWED_SCALES = (1, 2, 3, 4)

LOGO_POSITION_NAMES = ("left_top", "right_top", "right_bottom")
LOGO_CORNER_SIGNS = ((-1.0, 1.0), (1.0, 1.0), (1.0, -1.0))

# SVG layout constants (matching OpenSUSI_MPW_TR2026)
TILE_W = 140
TILE_H = 90
MARGIN = 30
HEADER_H = 40
ROW_LABEL_W = 30


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def build_positions(grid_x: int, grid_y: int, pitch_x: float, pitch_y: float) -> list[tuple[int, int, int, float, float]]:
    """Generate tile center positions: (0,0) top-left, left->right then top->bottom, centered at (0,0)."""
    positions: list[tuple[int, int, int, float, float]] = []
    x0 = (grid_x - 1) / 2.0
    y0 = (grid_y - 1) / 2.0
    for tile_index, (row, col) in enumerate((r, c) for r in range(grid_y) for c in range(grid_x)):
        x = (col - x0) * pitch_x
        y = (y0 - row) * pitch_y
        positions.append((tile_index, row, col, x, y))
    return positions


def get_all_cell_names(layout: pya.Layout) -> set[str]:
    names: set[str] = set()
    for idx in range(layout.cells()):
        c = layout.cell(idx)
        if c is not None and c.name:
            names.add(c.name)
    return names


def read_single_top_gds(layout: pya.Layout, gds_path: Path) -> pya.Cell:
    if not gds_path.is_file():
        raise FileNotFoundError(f"GDS not found: {gds_path}")
    before = {c.name for c in layout.top_cells()}
    layout.read(str(gds_path))
    after = {c.name for c in layout.top_cells()}
    added = sorted(after - before)
    if len(added) != 1:
        raise RuntimeError(f"GDS must add exactly 1 top cell: {gds_path} (added={added})")
    cell = layout.cell(added[0])
    if cell is None:
        raise RuntimeError(f"Cell not found after reading {gds_path}")
    return cell


def insert_instance(parent: pya.Cell, child: pya.Cell, x_um: float, y_um: float, dbu: float) -> None:
    trans = pya.Trans(pya.Point(int(round(x_um / dbu)), int(round(y_um / dbu))))
    parent.insert(pya.CellInstArray(child.cell_index(), trans))


def load_ascii_cells(layout: pya.Layout, text_gds: Path) -> dict[str, pya.Cell]:
    if not text_gds.is_file():
        raise FileNotFoundError(f"Glyph GDS not found: {text_gds}")
    before = get_all_cell_names(layout)
    layout.read(str(text_gds))
    new_names = get_all_cell_names(layout) - before

    ascii_cells: dict[str, pya.Cell] = {}
    for idx in range(layout.cells()):
        c = layout.cell(idx)
        if c is None or c.name not in new_names or not c.name.startswith(ASCII_CELL_PREFIX):
            continue
        try:
            code = int(c.name[len(ASCII_CELL_PREFIX):], 16)
            ascii_cells[chr(code)] = c
        except ValueError:
            continue
    if not ascii_cells:
        raise RuntimeError(f"No {ASCII_CELL_PREFIX}XX cells found in {text_gds}")
    return ascii_cells


def text_width_um(layout: pya.Layout, ascii_cells: dict[str, pya.Cell], text: str) -> float:
    dbu = layout.dbu
    w = 0.0
    for i, ch in enumerate(text):
        w += ascii_cells[ch].bbox().width() * dbu
        if i != len(text) - 1:
            w += XY_CHAR_SPACE_UM
    return w


def create_xy_line_cell(
    layout: pya.Layout,
    text: str,
    ascii_cells: dict[str, pya.Cell],
    scale: int,
    cache: dict[tuple[str, int], pya.Cell],
) -> pya.Cell:
    key = (text, scale)
    if key in cache:
        return cache[key]
    cell = layout.create_cell(f"XY_{text}_{scale}X")
    dbu = layout.dbu
    cx = 0.0
    for i, ch in enumerate(text):
        g = ascii_cells[ch]
        gw = g.bbox().width() * dbu
        trans = pya.CplxTrans(scale, 0, False, int(round(cx / dbu)), 0)
        cell.insert(pya.CellInstArray(g.cell_index(), trans))
        cx += gw * scale
        if i != len(text) - 1:
            cx += XY_CHAR_SPACE_UM * scale
    cache[key] = cell
    return cell


def get_or_load_logo(
    layout: pya.Layout,
    logo_path: Path,
    logo_cfg: dict[str, Any],
    logo_cache: dict[str, pya.Cell],
    allow_fallback: bool = True,
) -> pya.Cell:
    key = str(logo_path)
    if key in logo_cache:
        return logo_cache[key]

    cell = read_single_top_gds(layout, logo_path)
    lim_x = float(logo_cfg["bbox_x_um"])
    lim_y = float(logo_cfg["bbox_y_um"])
    box = cell.bbox()
    w_um = box.width() * layout.dbu
    h_um = box.height() * layout.dbu

    if w_um > lim_x or h_um > lim_y:
        layout.prune_cell(cell.cell_index())
        if not allow_fallback:
            raise RuntimeError(f"Fallback logo exceeds bbox limit: {logo_path} ({w_um:.1f}x{h_um:.1f} um)")
        print(f"WARNING: logo {logo_path.name} exceeds {lim_x}x{lim_y} um; using fallback {logo_cfg['fallback']}")
        fb_path = ROOT / logo_cfg["dir"] / logo_cfg["fallback"]
        fb_cell = get_or_load_logo(layout, fb_path, logo_cfg, logo_cache, allow_fallback=False)
        logo_cache[key] = fb_cell
        return fb_cell

    logo_cache[key] = cell
    return cell


def build_user_wrapper(
    layout: pya.Layout,
    user_cell: pya.Cell,
    tile_seq: int,
    row: int,
    col: int,
    logo_cfg: dict[str, Any],
    logo_map: dict[str, dict[str, str]],
    logo_cache: dict[str, pya.Cell],
    xy_cfg: dict[str, Any],
    ascii_cells: dict[str, pya.Cell],
    xy_cache: dict[tuple[str, int], pya.Cell],
) -> pya.Cell:
    wrapper = layout.create_cell(f"WRAP_{user_cell.name}")
    dbu = layout.dbu

    # 1. User MDP GDS at tile center (0, 0)
    insert_instance(wrapper, user_cell, 0.0, 0.0, dbu)

    # 2. Corner logos (outer-edge-aligned to placement_outer_margin_um)
    tile_logos = logo_map.get(str(tile_seq), {})
    default_logos = logo_map.get("default", {})
    margin = float(logo_cfg["placement_outer_margin_um"])

    for pos_name, (sx, sy) in zip(LOGO_POSITION_NAMES, LOGO_CORNER_SIGNS):
        fname = tile_logos.get(pos_name) or default_logos.get(pos_name) or logo_cfg["default"]
        logo_cell = get_or_load_logo(layout, ROOT / logo_cfg["dir"] / fname, logo_cfg, logo_cache)
        box = logo_cell.bbox()
        x_um = sx * (margin - (box.width() * dbu) / 2.0)
        y_um = sy * (margin - (box.height() * dbu) / 2.0)
        insert_instance(wrapper, logo_cell, x_um, y_um, dbu)

    # 3. Bottom-left multi-line XY mark
    lines = [str(t).format(row=row, col=col) for t in xy_cfg["lines"]]
    bbox_x = float(xy_cfg["bbox_x_um"])
    bbox_y = float(xy_cfg["bbox_y_um"])
    line_pitch = float(xy_cfg["line_pitch_um"])
    xy_x = float(xy_cfg["placement_x_um"])
    xy_y = float(xy_cfg["placement_y_um"])

    placed_y = 0.0
    line_specs: list[tuple[pya.Cell, float]] = []
    for line_text in reversed(lines):
        chosen = None
        chosen_scale = 1
        chosen_h = 0.0
        for scale in sorted(XY_ALLOWED_SCALES, reverse=True):
            if text_width_um(layout, ascii_cells, line_text) * scale > bbox_x:
                continue
            cand = create_xy_line_cell(layout, line_text, ascii_cells, scale, xy_cache)
            h_um = cand.bbox().height() * dbu
            if placed_y + h_um > bbox_y:
                continue
            chosen = cand
            chosen_scale = scale
            chosen_h = h_um
            break
        if chosen is None:
            raise RuntimeError(f"XY mark line does not fit bbox ({bbox_x}x{bbox_y} um): '{line_text}'")
        line_specs.append((chosen, placed_y))
        placed_y += max(line_pitch * chosen_scale, chosen_h)

    for lcell, ly in line_specs:
        insert_instance(wrapper, lcell, xy_x, xy_y + ly, dbu)

    return wrapper


def write_users_md(manifest: dict[str, Any], out_path: Path) -> None:
    entries = sorted(
        [e for e in manifest["entries"] if e["type"] in {"teg", "user"}],
        key=lambda e: (e["row"], e["col"]),
    )
    lines = [
        f"# {manifest['shuttle_name']} — Users & Tile Map",
        "",
    ]
    if manifest.get("dry_run"):
        superseded = int(manifest.get("superseded_count", 0))
        note = f"> **DryRun Mode** (`dry_run: true`, capacity `{manifest.get('user_count', 0)}/{manifest.get('max_user_tiles', 63)}` user tiles; wrap-around enabled"
        if superseded > 0:
            note += f", `{superseded}` older dry-run submission(s) superseded"
        note += ")."
        lines.extend([note, ""])
    lines.extend([
        "| Tile (col,row) | Seq | X (µm) | Y (µm) | Project ID | GitHub ID | Top Cell |",
        "| :---: | :---: | ---: | ---: | :--- | :--- | :--- |",
    ])
    for e in entries:
        seq = e.get("submissionSequence")
        raw_seq = e.get("rawSubmissionSequence")
        if seq is None:
            seq_str = "TEG"
        elif raw_seq is not None and raw_seq != seq:
            seq_str = f"{seq} (raw #{raw_seq})"
        else:
            seq_str = str(seq)
        proj = e.get("projectId") or "000_system"
        lines.append(
            f"| ({e['col']},{e['row']}) | {seq_str} | {int(round(e['x']))} | {int(round(e['y']))} "
            f"| `{proj}` | `{e['githubId']}` | `{e['gdsTopCell']}` |"
        )
    lines.append("")
    out_path.write_text("\n".join(lines), encoding="utf-8")


def write_users_svg(manifest: dict[str, Any], out_path: Path) -> None:
    gx = int(manifest["grid"]["x"])
    gy = int(manifest["grid"]["y"])
    repo = manifest.get("repository", "OpenSUSI/OpenSUSI_AI_MPW_TR2027_TEST")
    width = ROW_LABEL_W + MARGIN * 2 + gx * TILE_W
    height = HEADER_H + MARGIN * 2 + gy * TILE_H

    by_tile = {(e["col"], e["row"]): e for e in manifest["entries"]}
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        """<style>
text { font-family: Arial, sans-serif; fill: #0f172a; }
.tile { fill: #ffffff; stroke: #334155; stroke-width: 1; }
.tile-teg { fill: #cdd6c1; }
.tile-user { fill: #ffe8f4; stroke: #d81b60; stroke-width: 1.5; }
.tile-fill { fill: #f7f7f7; }
.grid-label { font-size: 12px; fill: #475569; }
.title { font-size: 18px; font-weight: bold; }
.tile-title { font-size: 12px; font-weight: bold; }
.tile-sub { font-size: 10px; fill: #334155; }
.tile-meta { font-size: 9.5px; fill: #64748b; }
</style>""",
        f'<text class="title" x="{MARGIN}" y="{MARGIN}">{escape(manifest["shuttle_name"])} (8x8 Reticle)</text>',
    ]

    for col in range(gx):
        x = ROW_LABEL_W + MARGIN + col * TILE_W
        parts.append(f'<text class="grid-label" x="{x + TILE_W / 2}" y="{HEADER_H + 15}" text-anchor="middle">{col}</text>')
    for row in range(gy):
        y = HEADER_H + MARGIN + row * TILE_H
        parts.append(
            f'<text class="grid-label" x="{ROW_LABEL_W + MARGIN - 10}" y="{y + TILE_H / 2}" '
            f'text-anchor="end" dominant-baseline="middle">{row}</text>'
        )

    for row in range(gy):
        for col in range(gx):
            x = ROW_LABEL_W + MARGIN + col * TILE_W
            y = HEADER_H + MARGIN + row * TILE_H
            e = by_tile[(col, row)]
            etype = e["type"]
            if etype == "teg":
                cls, title, sub, meta = "tile tile-teg", "TEG", e["gdsTopCell"], "000_system"
                href = f"https://github.com/{repo}/tree/main/platform/shuttle/system"
            elif etype == "user":
                cls, title, sub, meta = "tile tile-user", e["projectId"], e["gdsTopCell"], f"@{e['githubId']}"
                href = f"https://github.com/{repo}/tree/main/designs/{e['projectId']}"
            else:
                cls, title, sub, meta = "tile tile-fill", "EMPTY", "GDSII_FILL", f"Tile ({col},{row})"
                href = f"https://github.com/{repo}/issues/new?template=new-chip-design.yml"

            parts.append(f'<a href="{escape(href)}" target="_blank">')
            parts.append(f'<rect class="{cls}" x="{x}" y="{y}" width="{TILE_W}" height="{TILE_H}" />')
            parts.append(f'<text class="tile-title" x="{x + 6}" y="{y + 18}">{escape(title)}</text>')
            parts.append(f'<text class="tile-sub" x="{x + 6}" y="{y + 36}">{escape(sub)}</text>')
            parts.append(f'<text class="tile-meta" x="{x + 6}" y="{y + 54}">{escape(meta)}</text>')
            parts.append(f'<text class="tile-meta" x="{x + 6}" y="{y + 72}">({col},{row}) {int(e["x"])},{int(e["y"])}</text>')
            parts.append("</a>")

    parts.append("</svg>")
    out_path.write_text("\n".join(parts) + "\n", encoding="utf-8")


def main() -> None:
    shuttle = load_shuttle(ROOT)
    dry_run = is_dry_run(shuttle)
    max_user_tiles = get_max_user_tiles(shuttle)

    ret = shuttle["reticle"]
    logo_cfg = shuttle["logo"]
    xy_cfg = shuttle["xy_mark"]
    logo_map_raw = load_yaml(ROOT / logo_cfg["logo_map"]) if (ROOT / logo_cfg["logo_map"]).is_file() else {}
    logo_map = {str(k): v for k, v in (logo_map_raw.get("tile_num") or {}).items() if isinstance(v, dict)}

    gx, gy = int(ret["grid_cols"]), int(ret["grid_rows"])
    px, py = float(ret["slot_pitch_x_um"]), float(ret["slot_pitch_y_um"])
    top_cell_name = shuttle["shuttle"]["top_cell"]

    gds_root = Path(globals().get("gds_root") or os.environ.get("SHUTTLE_GDS_ROOT") or str(ROOT / "output"))
    out_dir = ROOT / "output/shuttle"
    out_dir.mkdir(parents=True, exist_ok=True)

    positions = build_positions(gx, gy, px, py)

    all_merged_slots = collect_merged_slots(ROOT)
    merged_slots, superseded_slots = resolve_tile_slots(
        all_merged_slots,
        max_user_tiles=max_user_tiles,
        dry_run=dry_run,
    )
    print(
        f"SHUTTLE MODE: dry_run={dry_run}, merged={len(all_merged_slots)}, "
        f"placed={len(merged_slots)}/{max_user_tiles}, superseded={len(superseded_slots)}"
    )

    layout = pya.Layout()
    layout.dbu = 0.001
    top = layout.create_cell(top_cell_name)

    ascii_cells = load_ascii_cells(layout, ROOT / xy_cfg["text_gds"])
    logo_cache: dict[str, pya.Cell] = {}
    xy_cache: dict[tuple[str, int], pya.Cell] = {}

    entries: list[dict[str, Any]] = []
    start_user_index = 0

    # 1. Tile 0: System TEG (IP62_wladek60.gds)
    teg_rel = ret.get("teg_gds")
    if teg_rel:
        tile_idx, row, col, x, y = positions[0]
        teg_path = ROOT / teg_rel
        teg_cell = read_single_top_gds(layout, teg_path)
        insert_instance(top, teg_cell, x, y, layout.dbu)
        entries.append({
            "type": "teg",
            "tileIndex": tile_idx,
            "row": row,
            "col": col,
            "x": x,
            "y": y,
            "githubId": "000_system",
            "projectId": None,
            "submissionSequence": None,
            "gdsFile": teg_rel,
            "gdsTopCell": teg_cell.name,
        })
        start_user_index = 1
        print(f"TILE  0 (0,0): TEG  {teg_cell.name} @ ({x:.1f}, {y:.1f}) um")

    # 2. Tiles 1..N: Merged User IP62 MDP GDSII (with corner logos + XY marks)
    for offset, slot in enumerate(merged_slots):
        seq = int(slot["effective_sequence"])
        raw_seq = int(slot["raw_sequence"])
        project_id = str(slot["project_id"]).strip()
        tile_idx, row, col, x, y = positions[start_user_index + offset]

        design, _, pdir = load_design_and_pdk(f"designs/{project_id}", ROOT)
        top_cell = design["design"]["top_cell"]
        mdp_file = design.get("signoff", {}).get("mdp", {}).get("file", f"IP62_{project_id}.gds")
        github_id = design.get("project", {}).get("github_user", "unknown")

        # Prefer IP62 MDP GDS (matching OpenSUSI_MPW_TR2026 ALL_GDSII_MDP.gds)
        candidates = [
            gds_root / project_id / "gds" / mdp_file,
            gds_root / mdp_file,
            gds_root / project_id / "gds" / f"{top_cell}.gds",
        ]
        gds_path = next((c for c in candidates if c.is_file()), None)
        if gds_path is None:
            raise FileNotFoundError(f"MDP/GDS for merged project '{project_id}' not found in {candidates}")

        actual_sha = sha256_file(gds_path)
        sub_path = pdir / "submission.json"
        if sub_path.is_file():
            sub = json.loads(sub_path.read_text(encoding="utf-8"))
            art_key = "mdp_gds" if gds_path.name == mdp_file else "gds"
            expected_sha = (sub.get("artifacts", {}).get(art_key) or {}).get("sha256", "")
            if expected_sha and expected_sha != actual_sha:
                raise RuntimeError(f"SHA256 mismatch for {project_id} ({gds_path.name}): expected {expected_sha}, got {actual_sha}")

        user_cell = read_single_top_gds(layout, gds_path)
        box = user_cell.bbox()
        if box.width() * layout.dbu > px + 1e-3 or box.height() * layout.dbu > py + 1e-3:
            raise RuntimeError(f"User GDS exceeds tile pitch {px}x{py} um: {gds_path}")

        wrapper = build_user_wrapper(
            layout, user_cell, seq, row, col,
            logo_cfg, logo_map, logo_cache, xy_cfg, ascii_cells, xy_cache,
        )
        insert_instance(top, wrapper, x, y, layout.dbu)
        entries.append({
            "type": "user",
            "tileIndex": tile_idx,
            "row": row,
            "col": col,
            "x": x,
            "y": y,
            "githubId": github_id,
            "projectId": project_id,
            "submissionSequence": seq,
            "rawSubmissionSequence": raw_seq,
            "gdsFile": str(gds_path.relative_to(ROOT)) if gds_path.is_relative_to(ROOT) else gds_path.name,
            "gdsTopCell": user_cell.name,
            "gdsSha256": actual_sha,
        })
        print(f"TILE {tile_idx:2d} ({col},{row}): USER {project_id} ({user_cell.name}) @ ({x:.1f}, {y:.1f}) um [seq={seq}, raw={raw_seq}]")

    # 3. Remaining empty tiles: System Fill (GDSII_FILL.gds)
    fill_start = start_user_index + len(merged_slots)
    fill_rel = ret["fill_gds"]
    fill_cell = read_single_top_gds(layout, ROOT / fill_rel)
    for tile_idx, row, col, x, y in positions[fill_start:]:
        insert_instance(top, fill_cell, x, y, layout.dbu)
        entries.append({
            "type": "fill",
            "tileIndex": tile_idx,
            "row": row,
            "col": col,
            "x": x,
            "y": y,
            "githubId": "000_system",
            "projectId": None,
            "submissionSequence": None,
            "gdsFile": fill_rel,
            "gdsTopCell": fill_cell.name,
        })
    print(f"FILLED {len(positions) - fill_start} open tiles with {fill_cell.name}")

    # 4. Write ALL_GDSII_MDP.gds + shuttle/manifest.json + USERS.md + USERS.svg
    out_gds = out_dir / "ALL_GDSII_MDP.gds"
    layout.write(str(out_gds))
    gds_sha = sha256_file(out_gds)
    tb = top.dbbox()

    manifest = {
        "schema_version": 1,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "shuttle_id": shuttle["shuttle"]["id"],
        "shuttle_name": shuttle["shuttle"]["name"],
        "repository": shuttle["shuttle"]["repository"],
        "dry_run": dry_run,
        "top_cell": top_cell_name,
        "grid": {"x": gx, "y": gy},
        "pitch": {"x": px, "y": py},
        "max_user_tiles": max_user_tiles,
        "bbox_um": [round(tb.left, 2), round(tb.bottom, 2), round(tb.right, 2), round(tb.top, 2)],
        "output_gds": str(out_gds.relative_to(ROOT)),
        "output_gds_sha256": gds_sha,
        "user_count": len(merged_slots),
        "total_merged_submissions": len(all_merged_slots),
        "superseded_count": len(superseded_slots),
        "entries": entries,
    }
    (ROOT / "shuttle/manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    write_users_md(manifest, ROOT / "USERS.md")
    write_users_svg(manifest, ROOT / "USERS.svg")

    print(
        f"SHUTTLE ASSEMBLED: {out_gds} ({out_gds.stat().st_size:,} bytes, "
        f"bbox={manifest['bbox_um']} um, users={len(merged_slots)}/{max_user_tiles}, "
        f"dry_run={dry_run}, superseded={len(superseded_slots)}, sha256={gds_sha[:12]}...)"
    )


if __name__ == "__main__":
    main()
