#!/usr/bin/env python3
"""
Parses a structured GitHub Issue Form body (new-chip-design.yml) and scaffolds
designs/<project_id>/ for the OpenSUSI Aggregation Site (OpenSUSI_AI_MPW_TR2027_TEST).

Usage:
  python3 platform/scripts/scaffold_project.py \
      --issue-number 12 --github-user alice --issue-body-file /tmp/issue.md
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from config_loader import load_shuttle, repo_root


KNOWN_FORM_HEADINGS = (
    "project id",
    "project_id",
    "project title",
    "title",
    "top module",
    "top_module",
    "target clock",
    "clock_mhz",
    "slot size",
    "slot_size",
    "functional specification",
    "design specification",
    "design_spec",
    "references",
)


def parse_issue_form(body: str) -> dict[str, str]:
    """Parse GitHub Issue Form markdown sections ('### Heading\\n\\nValue')."""
    sections: dict[str, str] = {}
    current_key: str | None = None
    buf: list[str] = []

    for line in body.splitlines():
        m = re.match(r"^###\s+(.+?)\s*$", line)
        if m:
            heading = m.group(1).strip().lower()
            if any(k in heading for k in KNOWN_FORM_HEADINGS):
                if current_key is not None:
                    sections[current_key] = "\n".join(buf).strip()
                current_key = heading
                buf = []
                continue
        buf.append(line)
    if current_key is not None:
        sections[current_key] = "\n".join(buf).strip()

    def pick(*keys: str, default: str = "") -> str:
        for k in keys:
            for sk, sv in sections.items():
                if k in sk:
                    val = sv.strip()
                    if val and val != "_No response_":
                        return val
        return default

    return {
        "project_id": pick("project id", "project_id"),
        "title": pick("project title", "title", default="AI-Designed TR-1um Chip"),
        "top_module": pick("top module", "top_module", default="top"),
        "clock_mhz": pick("target clock", "clock_mhz", default="10"),
        "slot_size": pick("slot size", "slot_size", default="1x1"),
        "design_spec": pick("functional specification", "design specification", "design_spec"),
        "references": pick("references", default=""),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Scaffold a new project from a GitHub Issue Form")
    parser.add_argument("--issue-number", type=int, required=True)
    parser.add_argument("--github-user", required=True)
    parser.add_argument("--issue-body-file", required=True)
    parser.add_argument("--force", action="store_true", help="Allow updating existing scaffold metadata")
    parser.add_argument("--dry-run", action="store_true", help="Parse and emit metadata JSON without writing project files")
    parser.add_argument("--output-json", default="", help="Optional path to emit parsed metadata JSON")
    args = parser.parse_args()

    root = repo_root()
    shuttle = load_shuttle(root)
    body = Path(args.issue_body_file).read_text(encoding="utf-8")
    parsed = parse_issue_form(body)

    project_id = parsed["project_id"].strip().lower()
    if not re.fullmatch(r"[a-z][a-z0-9_]{2,23}", project_id):
        print(f"ERROR: Invalid project_id '{project_id}'. Must match ^[a-z][a-z0-9_]{{2,23}}$.", file=sys.stderr)
        sys.exit(1)

    top_module = parsed["top_module"].strip() or "top"
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", top_module):
        print(f"ERROR: Invalid top_module '{top_module}'.", file=sys.stderr)
        sys.exit(1)

    try:
        clk_mhz = float(re.findall(r"[\d.]+", parsed["clock_mhz"])[0])
        if clk_mhz <= 0:
            raise ValueError
    except Exception:
        clk_mhz = 10.0
    clk_period_ns = round(1000.0 / clk_mhz, 2)

    pdk_name = shuttle["pdk"]["name"]
    pdk_profile = shuttle["pdk"]["profile"]
    top_cell = f"tr_1um_{project_id}"
    title = parsed["title"].replace('"', "'")

    meta = {
        "project_id": project_id,
        "project_dir": f"designs/{project_id}",
        "branch_name": f"design/issue-{args.issue_number}-{project_id}",
        "top_module": top_module,
        "top_cell": top_cell,
        "clock_mhz": clk_mhz,
        "clock_period_ns": clk_period_ns,
    }
    if args.dry_run:
        if args.output_json:
            Path(args.output_json).write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(meta, indent=2))
        return

    pdir = root / "designs" / project_id
    if pdir.exists() and not args.force:
        print(f"ERROR: Project directory already exists: designs/{project_id}", file=sys.stderr)
        sys.exit(1)

    for sub in ("docs", "rtl", "constraints", "verification/testbench", "reports"):
        (pdir / sub).mkdir(parents=True, exist_ok=True)

    design_yaml = f"""# ==============================================================================
# Project Design Manifest — designs/{project_id}/design.yaml
# Auto-scaffolded from Issue #{args.issue_number} by scaffold_project.py
# ==============================================================================

schema_version: 1

project:
  name: "{project_id}"
  title: "{title}"
  author: "{args.github_user}"
  github_user: "{args.github_user}"
  issue_number: {args.issue_number}
  slot_size: "{parsed['slot_size']}"
  description: "{title}"

pdk:
  name: "{pdk_name}"
  profile: "{pdk_profile}"

design:
  top_module: "{top_module}"
  top_cell: "{top_cell}"
  rtl_files:
    - "rtl/top.v"
  constraints:
    sdc: "constraints/timing.sdc"
    pin_order: "constraints/pin_order.cfg"

targets:
  clock_port: "clk"
  clock_period_ns: {clk_period_ns}
  max_utilization_pct: 80.0
  max_stdcells: 600
  target_fmax_mhz: {clk_mhz}

verification:
  testbench: "verification/testbench/tb_top.v"
  sim_timeout_sec: 60

signoff:
  precheck: true
  drc: true
  lvs:
    enabled: true
    netlist_only: false
    strict_ports: true
  mdp:
    enabled: true
    file: "IP62_{project_id}.gds"
  sta:
    enabled: true
"""
    (pdir / "design.yaml").write_text(design_yaml, encoding="utf-8")

    spec_md = f"""# Design Specification — `{project_id}`

- **Issue**: #{args.issue_number}
- **Designer**: @{args.github_user}
- **Shuttle**: `{shuttle['shuttle']['id']}`
- **Target PDK**: `{pdk_name}` (1.0 um CMOS, 2-Metal M1/M2, 5.0 V, 16-pad `OSS_FRAME_GIO` — 14 signal pads + VDD/VSS)
- **Top Module**: `{top_module}`
- **Top Cell**: `{top_cell}`
- **Target Clock**: {clk_mhz} MHz (`{clk_period_ns}` ns period)

---

## Functional & Pinout Specification

{parsed['design_spec'] or '_No functional specification provided in Issue._'}
"""
    if parsed["references"]:
        spec_md += f"\n---\n\n## References\n\n{parsed['references']}\n"

    (pdir / "docs/design-spec.md").write_text(spec_md, encoding="utf-8")

    meta = {
        "project_id": project_id,
        "project_dir": f"designs/{project_id}",
        "branch_name": f"design/issue-{args.issue_number}-{project_id}",
        "top_module": top_module,
        "top_cell": top_cell,
        "clock_mhz": clk_mhz,
        "clock_period_ns": clk_period_ns,
    }
    if args.output_json:
        Path(args.output_json).write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
