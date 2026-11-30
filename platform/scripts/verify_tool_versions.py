#!/usr/bin/env python3
"""
Verifies installed EDA tool versions against tools/versions.yaml.
Use --strict inside OpenSUSI-EDA-Container CI; default mode logs warnings on local dev machines.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from config_loader import load_yaml, repo_root


def probe_cmd(cmd: list[str]) -> str:
    try:
        out = subprocess.check_output(cmd, stderr=subprocess.STDOUT, text=True, timeout=10)
        return out.strip().splitlines()[0] if out.strip() else ""
    except Exception:
        return ""


def find_klayout() -> str:
    cand = os.environ.get("KLAYOUT_BIN") or shutil.which("klayout")
    if cand:
        return cand
    mac = "/Applications/klayout.app/Contents/MacOS/klayout"
    return mac if os.path.isfile(mac) else ""


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--strict", action="store_true", help="Fail if any required tool is missing or mismatched")
    args = parser.parse_args()

    root = repo_root()
    manifest = load_yaml(root / "tools/versions.yaml")
    eda = manifest.get("eda_tools", {})

    klayout_bin = find_klayout()
    probes = {
        "iverilog": (shutil.which("iverilog") or "", ["iverilog", "-V"]),
        "yosys": (shutil.which("yosys") or "", ["yosys", "-V"]),
        "openroad": (shutil.which("openroad") or "", ["openroad", "-version"]),
        "klayout": (klayout_bin, [klayout_bin, "-v"] if klayout_bin else []),
    }

    mismatches = []
    print("=== Tool Version Check (vs tools/versions.yaml) ===")
    for tool, expected in eda.items():
        if tool not in probes:
            continue
        binary, cmd = probes[tool]
        if not binary:
            msg = f"{tool}: NOT FOUND (expected {expected})"
            print(f"  [MISS] {msg}")
            mismatches.append(msg)
            continue
        actual = probe_cmd(cmd)
        exp_str = str(expected)
        ok = bool(re.search(re.escape(exp_str), actual))
        tag = "OK" if ok else "WARN"
        print(f"  [{tag:4s}] {tool:10s} expected={exp_str:10s} actual='{actual}'")
        if not ok:
            mismatches.append(f"{tool}: expected '{exp_str}', got '{actual}'")

    if mismatches and args.strict:
        print(f"TOOL VERSION CHECK FAILED ({len(mismatches)} mismatch(es))", file=sys.stderr)
        sys.exit(1)
    print("TOOL VERSION CHECK COMPLETE")


if __name__ == "__main__":
    main()
