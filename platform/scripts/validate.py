#!/usr/bin/env python3
"""
Aggregation Site & Per-Project Schema, Port-Mapping, and Sign-Off Validator.

Usage:
  python3 platform/scripts/validate.py --project designs/<project_id> --stage pre
  python3 platform/scripts/validate.py --project designs/<project_id> --stage post
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from config_loader import (
    load_design_and_pdk,
    load_shuttle,
    parse_pin_order,
    repo_root,
    resolve_output_dir,
)
from tr1um_place import resolve_floorplan

REQUIRED_PLATFORM_FILES = [
    "README.md",
    "tools/versions.yaml",
    ".gemini/GEMINI.md",
    "shuttle/shuttle.yaml",
    "shuttle/participants.yaml",
    "shuttle/allocation.yaml",
    "platform/flow/common.sh",
    "platform/flow/synth.sh",
    "platform/flow/floorplan.sh",
    "platform/flow/place_route.sh",
    "platform/flow/signoff.sh",
    "platform/flow/run_all.sh",
    "platform/scripts/validate.py",
    "platform/scripts/package.py",
]


def parse_verilog_top_ports(rtl_paths: list[Path], top_module: str) -> dict[str, str]:
    combined = "\n".join(p.read_text(encoding="utf-8") for p in rtl_paths)
    combined = re.sub(r"/\*.*?\*/", "", combined, flags=re.DOTALL)
    combined = re.sub(r"//.*", "", combined)

    m = re.search(rf"\bmodule\s+{re.escape(top_module)}\b\s*(?:#\s*\([^)]*\))?\s*\((.*?)\)\s*;", combined, re.DOTALL)
    if not m:
        raise ValueError(f"Top module '{top_module}' not found in RTL files")
    header_ports = m.group(1)

    ports: dict[str, str] = {}
    dir_map = {"input": "IN", "output": "OUT", "inout": "INOUT"}
    port_decl_re = re.compile(
        r"\b(input|output|inout)\b\s*(?:wire|reg|logic)?\s*(?:signed)?\s*(?:\[\s*(\d+)\s*:\s*(\d+)\s*\])?\s*([A-Za-z_][A-Za-z0-9_]*)"
    )
    for dm in port_decl_re.finditer(header_ports):
        pdir = dir_map[dm.group(1)]
        msb, lsb, name = dm.group(2), dm.group(3), dm.group(4)
        if msb is not None and lsb is not None:
            hi, lo = int(msb), int(lsb)
            step = 1 if hi >= lo else -1
            for bit in range(lo, hi + step, step):
                ports[f"{name}[{bit}]"] = pdir
        else:
            ports[name] = pdir

    if not ports:
        raise ValueError(f"Could not extract ANSI ports for module '{top_module}'. Use Verilog-2001 ANSI port style.")
    return ports


def get_submission_mode(pdir: Path) -> tuple[str, dict[str, Any]]:
    sub_path = pdir / "submission.json"
    if not sub_path.is_file():
        return "rtl_source", {}
    try:
        sub = json.loads(sub_path.read_text(encoding="utf-8"))
        if isinstance(sub, dict):
            return str(sub.get("submission_mode") or "rtl_source"), sub
    except Exception:
        pass
    return "rtl_source", {}


def validate_custom_url_submission(pdir: Path, design: dict[str, Any], sub: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    project_id = pdir.name
    top_cell = design.get("design", {}).get("top_cell", "")
    run_re = re.compile(
        r"^https://github\.com/[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})/[A-Za-z0-9._-]{1,100}/actions/runs/[0-9]{1,20}/?$"
    )
    if sub.get("schema_version") != 1:
        errors.append(f"[CUSTOM_GDS] submission.json schema_version must be 1, got {sub.get('schema_version')}")
    if sub.get("project_id") != project_id:
        errors.append(f"[CUSTOM_GDS] submission.json project_id '{sub.get('project_id')}' != '{project_id}'")
    if sub.get("top_cell") != top_cell:
        errors.append(f"[CUSTOM_GDS] submission.json top_cell '{sub.get('top_cell')}' != '{top_cell}'")
    src_url = str((sub.get("source") or {}).get("url") or "").strip()
    if not run_re.fullmatch(src_url):
        errors.append(f"[CUSTOM_GDS] submission.json source.url must be a valid GitHub Actions Run URL, got '{src_url}'")
    return errors


def validate_prebuilt_submission(pdir: Path, design: dict[str, Any], sub: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    project_id = pdir.name
    top_cell = design.get("design", {}).get("top_cell", "")
    lvs_enabled = bool(design.get("signoff", {}).get("lvs", {}).get("enabled", True))
    hex64 = re.compile(r"^[0-9a-f]{64}$")

    if sub.get("schema_version") != 1:
        errors.append(f"[BUNDLE] submission.json schema_version must be 1, got {sub.get('schema_version')}")
    if sub.get("project_id") != project_id:
        errors.append(f"[BUNDLE] submission.json project_id '{sub.get('project_id')}' != '{project_id}'")
    if sub.get("top_cell") != top_cell:
        errors.append(f"[BUNDLE] submission.json top_cell '{sub.get('top_cell')}' != '{top_cell}'")
    if sub.get("signoff_status") != "PASS":
        errors.append(f"[BUNDLE] submission.json signoff_status must be 'PASS', got '{sub.get('signoff_status')}'")

    src = sub.get("source") or {}
    bundle_url = str(src.get("bundle_url") or "").strip()
    gcs_uri = str(sub.get("gcs_uri") or "").strip()
    if not (bundle_url.startswith("https://") or gcs_uri.startswith("gs://")):
        errors.append("[BUNDLE] submission.json must provide https:// source.bundle_url or gs:// gcs_uri")

    arts = sub.get("artifacts") or {}
    req_arts = ["bundle", "gds", "mdp_gds"] + (["spice"] if lvs_enabled else [])
    for key in req_arts:
        entry = arts.get(key)
        if not isinstance(entry, dict) or not entry.get("filename") or not hex64.fullmatch(str(entry.get("sha256", ""))):
            errors.append(f"[BUNDLE] submission.json missing valid artifacts.{key} (filename + 64-hex sha256)")

    summary_path = pdir / "reports/summary.json"
    if not summary_path.is_file():
        errors.append(f"[BUNDLE] Missing required summary report: {summary_path}")
    else:
        try:
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            if summary.get("overall_status") != "PASS":
                errors.append(f"[BUNDLE] reports/summary.json overall_status is '{summary.get('overall_status')}' (expected 'PASS')")
            checks = summary.get("checks") or {}
            req_gates = ["precheck", "drc", "mdp_ip62"] + (["lvs"] if lvs_enabled else [])
            for gate in req_gates:
                if checks.get(gate) != "PASS":
                    errors.append(f"[BUNDLE] Mandatory gate '{gate}' must be PASS, got '{checks.get(gate)}'")
            metrics = summary.get("metrics") or {}
            if metrics.get("fill1_count", 0) != 0:
                errors.append(f"[BUNDLE] FILL1 cells must be 0, got {metrics.get('fill1_count')}")
            if metrics.get("klayout_drc_errors", 0) != 0:
                errors.append(f"[BUNDLE] klayout_drc_errors must be 0, got {metrics.get('klayout_drc_errors')}")
            if metrics.get("ip62_drc_errors", 0) != 0:
                errors.append(f"[BUNDLE] ip62_drc_errors must be 0, got {metrics.get('ip62_drc_errors')}")
            if lvs_enabled and metrics.get("lvs_match") is not True:
                errors.append(f"[BUNDLE] lvs_match must be true, got {metrics.get('lvs_match')}")
        except Exception as exc:
            errors.append(f"[BUNDLE] Failed parsing {summary_path}: {exc}")

    return errors


def validate_pre(root: Path, project: str | None) -> list[str]:
    errors: list[str] = []

    for f in REQUIRED_PLATFORM_FILES:
        if not (root / f).is_file():
            errors.append(f"[PLATFORM] Missing required file: {f}")

    if errors:
        return errors

    try:
        shuttle = load_shuttle(root)
        design, pdk, pdir = load_design_and_pdk(project, root)
    except Exception as exc:
        return [f"[SCHEMA] Failed loading shuttle/design/pdk manifests: {exc}"]

    # Project directory must live under designs/<project_id>
    if pdir.parent != (root / "designs").resolve():
        errors.append(f"[POLICY] Project directory must be directly under designs/, got: {pdir}")

    project_id = pdir.name
    if not re.fullmatch(r"[a-z][a-z0-9_]{2,23}", project_id):
        errors.append(f"[POLICY] Invalid project_id '{project_id}' (expected ^[a-z][a-z0-9_]{{2,23}}$)")

    if design.get("schema_version") != 1:
        errors.append(f"[SCHEMA] Unsupported schema_version: {design.get('schema_version')} (expected 1)")

    submission_mode, sub_data = get_submission_mode(pdir)
    is_prebuilt = submission_mode == "prebuilt_bundle"
    is_custom_url = submission_mode == "custom_url"
    is_artifact_only = is_prebuilt or is_custom_url

    required_sections = (
        ("project", "pdk", "design", "signoff")
        if is_custom_url
        else ("project", "pdk", "design", "targets", "verification", "signoff")
    )
    for sec in required_sections:
        if not isinstance(design.get(sec), dict):
            errors.append(f"[SCHEMA] Missing section '{sec}' in {pdir.name}/design.yaml")

    if design.get("project", {}).get("name") != project_id:
        errors.append(
            f"[POLICY] project.name '{design.get('project', {}).get('name')}' must match directory name '{project_id}'"
        )

    shuttle_pdk = shuttle.get("pdk", {}).get("name", "tr1um")
    if design.get("pdk", {}).get("name") != shuttle_pdk:
        errors.append(f"[POLICY] Project PDK '{design.get('pdk', {}).get('name')}' != shuttle PDK '{shuttle_pdk}'")

    des = design.get("design", {})
    top_module = des.get("top_module", "")
    top_cell = des.get("top_cell", "")
    prefix = pdk.get("technology", {}).get("top_cell_prefix", "")
    if not top_module:
        errors.append("[SCHEMA] design.top_module is empty")
    if not top_cell:
        errors.append("[SCHEMA] design.top_cell is empty")
    elif prefix and not top_cell.startswith(prefix):
        errors.append(f"[POLICY] design.top_cell '{top_cell}' must start with PDK prefix '{prefix}'")
    if top_cell and not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", top_cell):
        errors.append(f"[POLICY] design.top_cell '{top_cell}' contains invalid characters")

    # PDK readiness
    active_pdk_dir = root / "platform/pdk" / str(pdk.get("name", ""))
    if not active_pdk_dir.is_dir() or not any(active_pdk_dir.iterdir()):
        errors.append(
            f"[PDK] PDK directory 'platform/pdk/{pdk.get('name')}' is missing or empty "
            "(run: git submodule update --init --recursive)."
        )
    required_views = ["liberty", "tech_lef", "stdcell_gds", "primitives_v", "frame_gds"]
    if pdk.get("views", {}).get("cells_lef"):
        required_views.append("cells_lef")
    else:
        required_views.extend(["grt_cells_lef", "drt_cells_lef"])
    for view_key in required_views:
        rel = pdk.get("views", {}).get(view_key)
        if not rel or not (root / rel).exists():
            errors.append(f"[PDK] Missing view '{view_key}': {rel}")
    for deck_key in ("drc_deck", "lvs_deck"):
        rel = pdk.get("signoff", {}).get(deck_key)
        if not rel or not (root / rel).exists():
            errors.append(f"[PDK] Missing sign-off deck '{deck_key}': {rel}")

    # Project design files
    spec_path = pdir / "docs/design-spec.md"
    if not spec_path.is_file():
        errors.append(f"[DESIGN] Missing design-spec.md: {spec_path}")

    if is_prebuilt:
        errors.extend(validate_prebuilt_submission(pdir, design, sub_data))
    elif is_custom_url:
        errors.extend(validate_custom_url_submission(pdir, design, sub_data))

    rtl_rel = des.get("rtl_files") or []
    rtl_paths = [pdir / p for p in rtl_rel]
    sdc_rel = (des.get("constraints") or {}).get("sdc", "")
    pin_rel = (des.get("constraints") or {}).get("pin_order", "")
    tb_rel = (design.get("verification") or {}).get("testbench", "")
    sdc_path = (pdir / sdc_rel) if sdc_rel else None
    pin_path = (pdir / pin_rel) if pin_rel else None
    tb_path = (pdir / tb_rel) if tb_rel else None

    if not is_artifact_only:
        if not rtl_rel:
            errors.append("[DESIGN] design.rtl_files is empty")
        for p in rtl_paths:
            if not p.is_file():
                errors.append(f"[DESIGN] Missing RTL file: {p}")
        for label, p in [("SDC", sdc_path), ("pin_order.cfg", pin_path), ("testbench", tb_path)]:
            if p is None or not p.is_file():
                errors.append(f"[DESIGN] Missing {label}: {p}")

    if errors:
        return errors

    # Cross-check RTL ports vs constraints/pin_order.cfg vs TR-1um padframe
    # (Mandatory for rtl_source; also executed for prebuilt_bundle whenever RTL + pin_order are provided)
    has_rtl_and_pins = bool(rtl_paths) and all(p.is_file() for p in rtl_paths) and pin_path is not None and pin_path.is_file()
    if is_artifact_only and not has_rtl_and_pins:
        return errors

    try:
        rtl_ports = parse_verilog_top_ports(rtl_paths, top_module)
        assert pin_path is not None
        pin_entries = parse_pin_order(pin_path)
    except Exception as exc:
        errors.append(f"[PINS] {exc}")
        return errors

    seen_pads: set[str] = set()
    mapped_signals: dict[str, str] = {}
    valid_sig_pads = set(pdk.get("padframe", {}).get("signal_pads", []))
    pwr_pads = pdk.get("padframe", {}).get("power_pads", {})
    valid_all_pads = valid_sig_pads | set(pwr_pads.values())

    for entry in pin_entries:
        pad, sig, direction = entry["pad"], entry["signal"], entry["direction"]
        if pad in seen_pads:
            errors.append(f"[PINS] Duplicate pad assignment: {pad}")
        seen_pads.add(pad)
        if valid_all_pads and pad not in valid_all_pads:
            errors.append(f"[PINS] Unknown pad '{pad}' for PDK '{pdk.get('name')}'")
        if direction not in ("IN", "OUT", "POWER", "UNUSED"):
            errors.append(f"[PINS] Invalid direction '{direction}' on pad {pad}")
        if direction == "POWER":
            if pad == pwr_pads.get("vdd") and sig != "VDD":
                errors.append(f"[PINS] Power pad {pad} must be mapped to VDD, got '{sig}'")
            if pad == pwr_pads.get("vss") and sig != "VSS":
                errors.append(f"[PINS] Power pad {pad} must be mapped to VSS, got '{sig}'")
        elif direction in ("IN", "OUT"):
            if valid_sig_pads and pad not in valid_sig_pads:
                errors.append(f"[PINS] Signal '{sig}' assigned to non-signal pad '{pad}'")
            if sig in mapped_signals:
                errors.append(f"[PINS] Signal '{sig}' mapped to multiple pads")
            mapped_signals[sig] = direction

    for port_name, port_dir in sorted(rtl_ports.items()):
        if port_name not in mapped_signals:
            errors.append(f"[PINS] RTL port '{port_name}' ({port_dir}) is not mapped in pin_order.cfg")
        elif mapped_signals[port_name] != port_dir:
            errors.append(
                f"[PINS] Direction mismatch for '{port_name}': RTL has {port_dir}, pin_order.cfg has {mapped_signals[port_name]}"
            )
    for sig_name in sorted(mapped_signals):
        if sig_name not in rtl_ports:
            errors.append(f"[PINS] pin_order.cfg signal '{sig_name}' does not exist on RTL module '{top_module}'")

    clk_port = design.get("targets", {}).get("clock_port", "clk")
    if clk_port and clk_port not in rtl_ports:
        errors.append(f"[TARGETS] clock_port '{clk_port}' not found in RTL module '{top_module}'")

    if pdk.get("flow_driver") == "tr1um_2m" or pdk.get("name") == "tr1um":
        try:
            resolve_floorplan(design, pdk)
        except Exception as exc:
            errors.append(f"[FLOORPLAN] {exc}")

    return errors


def validate_post(root: Path, project: str | None) -> list[str]:
    errors = validate_pre(root, project)
    if errors:
        return errors

    design, _, pdir = load_design_and_pdk(project, root)
    out_dir = resolve_output_dir(pdir, root)
    submission_mode, _ = get_submission_mode(pdir)
    if submission_mode == "custom_url":
        cs_path = out_dir / "reports/custom_gds_signoff.json"
        if not cs_path.is_file():
            return [f"[SIGNOFF] Missing {cs_path} (run platform/scripts/verify_custom_gds.py --project {pdir.relative_to(root)} first)"]
        cs: dict[str, Any] = json.loads(cs_path.read_text(encoding="utf-8"))
        if cs.get("overall_status") != "PASS":
            errors.append(f"[SIGNOFF] custom_gds_signoff overall_status is '{cs.get('overall_status')}' (expected 'PASS')")
        mdp_file = design.get("signoff", {}).get("mdp", {}).get("file", f"IP62_{pdir.name}.gds")
        if not (out_dir / f"gds/{mdp_file}").is_file():
            errors.append(f"[ARTIFACTS] Missing required verified custom MDP GDS: {out_dir / 'gds' / mdp_file}")
        return errors

    if submission_mode == "prebuilt_bundle":
        bs_path = out_dir / "reports/bundle_signoff.json"
        if not bs_path.is_file():
            return [f"[SIGNOFF] Missing {bs_path} (run platform/scripts/verify_bundle.py --project {pdir.relative_to(root)} first)"]
        bs: dict[str, Any] = json.loads(bs_path.read_text(encoding="utf-8"))
        if bs.get("overall_status") != "PASS":
            errors.append(f"[SIGNOFF] bundle_signoff overall_status is '{bs.get('overall_status')}' (expected 'PASS')")
        top_cell = design["design"]["top_cell"]
        mdp_file = design.get("signoff", {}).get("mdp", {}).get("file", f"IP62_{pdir.name}.gds")
        for rel in (f"gds/{top_cell}.gds", f"gds/{mdp_file}"):
            if not (out_dir / rel).is_file():
                errors.append(f"[ARTIFACTS] Missing required verified bundle artifact: {out_dir / rel}")
        return errors

    summary_path = out_dir / "reports/summary.json"
    if not summary_path.is_file():
        return [f"[SIGNOFF] Missing {summary_path} (run platform/flow/run_all.sh --project {pdir.relative_to(root)} first)"]

    summary: dict[str, Any] = json.loads(summary_path.read_text(encoding="utf-8"))
    if summary.get("overall_status") != "PASS":
        errors.append(f"[SIGNOFF] overall_status is '{summary.get('overall_status')}' (expected 'PASS')")

    checks = summary.get("checks", {})
    for key in ("rtl_sim", "synth", "gl_sim", "floorplan", "route", "precheck", "drc", "lvs", "mdp_ip62", "sta"):
        if checks.get(key) != "PASS":
            errors.append(f"[SIGNOFF] Gate '{key}' did not pass: {checks.get(key)}")

    top_cell = design["design"]["top_cell"]
    for rel in (f"gds/{top_cell}.gds", f"gds/{top_cell}.cir"):
        if not (out_dir / rel).is_file():
            errors.append(f"[ARTIFACTS] Missing required output artifact: {out_dir / rel}")

    targets = design.get("targets", {})
    metrics = summary.get("metrics", {})
    max_cells = targets.get("max_stdcells")
    if max_cells is not None and metrics.get("stdcell_count", 0) > max_cells:
        errors.append(f"[PPA] stdcell_count {metrics.get('stdcell_count')} exceeds target max_stdcells {max_cells}")
    max_util = targets.get("max_utilization_pct")
    if max_util is not None and metrics.get("utilization_pct", 0.0) > max_util:
        errors.append(f"[PPA] utilization_pct {metrics.get('utilization_pct')} exceeds target {max_util}%")
    wns = metrics.get("sta_wns_ns")
    if wns is not None and wns < 0.0:
        errors.append(f"[PPA] Negative STA WNS detected: {wns} ns")

    return errors


def main() -> None:
    parser = argparse.ArgumentParser(description="OpenSUSI Aggregation Site Validator")
    parser.add_argument("--project", default=None, help="Project directory (e.g. designs/poc_alu4)")
    parser.add_argument("--stage", choices=["pre", "post"], default="pre")
    args = parser.parse_args()

    root = repo_root()
    errors = validate_pre(root, args.project) if args.stage == "pre" else validate_post(root, args.project)
    if errors:
        print(f"VALIDATION FAILED (stage={args.stage}): {len(errors)} issue(s)")
        for err in errors:
            print(f"  - {err}")
        sys.exit(1)

    print(f"VALIDATION PASSED (stage={args.stage}, project={args.project})")


if __name__ == "__main__":
    main()
