#!/usr/bin/env python3
"""
PR Path-Governance & Binary Hygiene Checker for OpenSUSI Aggregation Site.
Ensures designer PRs ONLY touch a single designs/<project_id>/ directory and
contain no forbidden heavy binaries (.gds, .oas, .def, .vcd, etc.).

Usage:
  python3 platform/scripts/check_pr_policy.py --base origin/main --head HEAD
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

FORBIDDEN_EXTS = {
    ".gds", ".oas", ".def", ".vvp", ".vcd", ".fst",
    ".lyrdb", ".lvsdb", ".extracted", ".gz", ".tar", ".zip",
}


def get_changed_files(base: str, head: str) -> list[str]:
    cmd = ["git", "diff", "--name-only", f"{base}...{head}"]
    out = subprocess.check_output(cmd, text=True).strip()
    return [line.strip() for line in out.splitlines() if line.strip()]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="origin/main")
    parser.add_argument("--head", default="HEAD")
    parser.add_argument("--output-json", default="")
    args = parser.parse_args()

    changed = get_changed_files(args.base, args.head)
    if not changed:
        print("ERROR: No changed files detected in PR.", file=sys.stderr)
        sys.exit(1)

    errors: list[str] = []
    projects: set[str] = set()

    for f in changed:
        parts = Path(f).parts
        if len(parts) < 3 or parts[0] != "designs":
            errors.append(f"[PATH] Forbidden path outside designs/<project_id>/: {f}")
            continue
        projects.add(parts[1])
        suffix = Path(f).suffix.lower()
        if suffix in FORBIDDEN_EXTS:
            errors.append(f"[BINARY] Forbidden heavy artifact committed to Git: {f}")

    if len(projects) > 1:
        errors.append(f"[SCOPE] PR modifies multiple projects ({sorted(projects)}); exactly 1 project per PR is allowed.")

    if errors:
        print("PR POLICY CHECK FAILED:")
        for e in errors:
            print(f"  - {e}")
        sys.exit(1)

    project_id = next(iter(projects))
    result = {
        "status": "PASS",
        "project_id": project_id,
        "project_dir": f"designs/{project_id}",
        "changed_files_count": len(changed),
    }
    if args.output_json:
        Path(args.output_json).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"PR POLICY CHECK PASS: project=designs/{project_id} ({len(changed)} files)")


if __name__ == "__main__":
    main()
