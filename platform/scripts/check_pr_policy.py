#!/usr/bin/env python3
"""
PR Path-Governance & Binary Hygiene Checker for OpenSUSI Aggregation Site.

Rules:
  - Chip design PRs (default, and ALL PRs from non-maintainers):
      MUST ONLY modify files inside a single `designs/<project_id>/` directory
      and MUST NOT commit forbidden heavy binaries (.gds, .oas, .def, .vcd, etc.).
  - Maintainer platform PRs (PR author listed with `role: maintainer` in
    `shuttle/participants.yaml` AND touching zero files under `designs/`):
      Allowed to modify platform/workflow files (still blocking heavy binaries)
      and reported as `mode: "platform"` so CI runs platform YAML/schema checks
      instead of single-chip clean-room sign-off.

Usage:
  python3 platform/scripts/check_pr_policy.py --base origin/main --head HEAD [--pr-author USER]
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parent.parent
sys.path.insert(0, str(SCRIPT_DIR))

from config_loader import load_yaml
from shuttle_slots import check_capacity_for_pr

FORBIDDEN_EXTS = {
    ".gds", ".oas", ".def", ".vvp", ".vcd", ".fst",
    ".lyrdb", ".lvsdb", ".extracted", ".gz", ".tar", ".zip",
}


def get_changed_files(base: str, head: str) -> list[str]:
    cmd = ["git", "diff", "--name-only", f"{base}...{head}"]
    out = subprocess.check_output(cmd, text=True).strip()
    return [line.strip() for line in out.splitlines() if line.strip()]


def load_maintainers(root: Path = ROOT) -> set[str]:
    pfile = root / "shuttle/participants.yaml"
    if not pfile.is_file():
        return set()
    data = load_yaml(pfile)
    return {
        str(p["github_user"]).strip()
        for p in data.get("participants", [])
        if isinstance(p, dict) and p.get("role") == "maintainer" and p.get("github_user")
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="origin/main")
    parser.add_argument("--head", default="HEAD")
    parser.add_argument("--pr-author", default="")
    parser.add_argument("--output-json", default="")
    args = parser.parse_args()

    changed = get_changed_files(args.base, args.head)
    if not changed:
        print("ERROR: No changed files detected in PR.", file=sys.stderr)
        sys.exit(1)

    errors: list[str] = []
    projects: set[str] = set()
    outside_files: list[str] = []

    for f in changed:
        suffix = Path(f).suffix.lower()
        if suffix in FORBIDDEN_EXTS:
            errors.append(f"[BINARY] Forbidden heavy artifact committed to Git: {f}")
        parts = Path(f).parts
        if len(parts) >= 3 and parts[0] == "designs":
            projects.add(parts[1])
        else:
            outside_files.append(f)

    maintainers = load_maintainers()
    pr_author = args.pr_author.strip()
    is_maintainer_platform_pr = (
        bool(pr_author)
        and pr_author in maintainers
        and not projects
        and bool(outside_files)
    )

    if is_maintainer_platform_pr:
        if errors:
            print("PR POLICY CHECK FAILED (platform PR):")
            for e in errors:
                print(f"  - {e}")
            sys.exit(1)
        result = {
            "status": "PASS",
            "mode": "platform",
            "project_id": "",
            "project_dir": "",
            "changed_files_count": len(changed),
        }
        if args.output_json:
            Path(args.output_json).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(f"PR POLICY CHECK PASS: mode=platform author={pr_author} ({len(changed)} files)")
        return

    for f in outside_files:
        errors.append(f"[PATH] Forbidden path outside designs/<project_id>/: {f}")

    if len(projects) > 1:
        errors.append(f"[SCOPE] PR modifies multiple projects ({sorted(projects)}); exactly 1 project per PR is allowed.")
    elif not projects and not outside_files:
        errors.append("[SCOPE] No design project files found.")

    capacity_msg = ""
    if len(projects) == 1 and not errors:
        cand_pid = next(iter(projects))
        cap_ok, capacity_msg = check_capacity_for_pr(ROOT, cand_pid, base_ref=args.base)
        if not cap_ok:
            errors.append(f"[CAPACITY] {capacity_msg}")

    if errors:
        print("PR POLICY CHECK FAILED:")
        for e in errors:
            print(f"  - {e}")
        sys.exit(1)

    project_id = next(iter(projects))
    result = {
        "status": "PASS",
        "mode": "design",
        "project_id": project_id,
        "project_dir": f"designs/{project_id}",
        "changed_files_count": len(changed),
    }
    if args.output_json:
        Path(args.output_json).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    if capacity_msg:
        print(f"CAPACITY CHECK: {capacity_msg}")
    print(f"PR POLICY CHECK PASS: mode=design project=designs/{project_id} ({len(changed)} files)")


if __name__ == "__main__":
    main()
