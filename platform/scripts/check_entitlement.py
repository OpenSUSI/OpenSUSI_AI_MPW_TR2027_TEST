#!/usr/bin/env python3
"""
Shuttle Slot Entitlement Gate Checker (Plan A: Wix EC -> Cloud Run + Firestore).
- Phase 1 (entitlement.mode == 'mock_pass'): Passes automatically for payment-free E2E testing.
- Phase 2 (entitlement.mode == 'firestore_strict'): Queries OpenSUSI Entitlement API to verify
  a valid RESERVED/CONSUMED Wix-paid shuttle slot is bound to this project & PR.

Usage:
  python3 platform/scripts/check_entitlement.py --project designs/<id> --pr-number 42
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from config_loader import load_design_and_pdk, load_shuttle, repo_root


def main() -> None:
    parser = argparse.ArgumentParser(description="OpenSUSI Shuttle Slot Entitlement Checker")
    parser.add_argument("--project", required=True, help="Project directory (e.g. designs/poc_alu4)")
    parser.add_argument("--pr-number", type=int, default=0)
    parser.add_argument("--pr-author", default=os.environ.get("PR_AUTHOR", ""))
    args = parser.parse_args()

    root = repo_root()
    shuttle = load_shuttle(root)
    design, _, pdir = load_design_and_pdk(args.project, root)

    ent = shuttle.get("entitlement", {})
    mode = os.environ.get("ENTITLEMENT_MODE") or ent.get("mode", "mock_pass")
    shuttle_id = shuttle["shuttle"]["id"]
    project_id = pdir.name
    slot_size = design.get("project", {}).get("slot_size", "1x1")

    if mode == "mock_pass":
        print(
            f"ENTITLEMENT CHECK PASS (mode=mock_pass): shuttle={shuttle_id}, "
            f"project={project_id}, pr=#{args.pr_number}, slot_size={slot_size}"
        )
        print("NOTE: Payment-free E2E mode active. Switch shuttle.yaml entitlement.mode -> 'firestore_strict' in Phase 2.")
        return

    if mode == "firestore_strict":
        api_url = (os.environ.get("ENTITLEMENT_API_URL") or ent.get("api_url", "")).rstrip("/")
        if not api_url:
            print("ERROR: entitlement.mode=firestore_strict requires entitlement.api_url", file=sys.stderr)
            sys.exit(1)
        url = (
            f"{api_url}/v1/entitlements/verify"
            f"?shuttle_id={shuttle_id}&project_id={project_id}&pr_number={args.pr_number}&slot_size={slot_size}"
        )
        if args.pr_author.strip():
            url += f"&pr_author={args.pr_author.strip()}"
        req = urllib.request.Request(url, method="GET")
        token = os.environ.get("ENTITLEMENT_ID_TOKEN", "")
        if token:
            req.add_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except Exception as exc:
            print(f"ENTITLEMENT CHECK FAIL: API request error: {exc}", file=sys.stderr)
            sys.exit(1)

        if data.get("allowed") is True and data.get("status") in ("RESERVED", "CONSUMED"):
            print(f"ENTITLEMENT CHECK PASS: entitlement_id={data.get('entitlement_id')}, status={data.get('status')}")
            return

        portal = ent.get("portal_url", "https://portal.opensusi.org/claim")
        print(
            f"ENTITLEMENT CHECK FAIL: No paid shuttle slot bound to {project_id} (PR #{args.pr_number}).\n"
            f"Purchase a shuttle slot on OpenSUSI Wix Store and bind it here: {portal}?shuttle={shuttle_id}&pr={args.pr_number}",
            file=sys.stderr,
        )
        sys.exit(1)

    print(f"ERROR: Unknown entitlement.mode '{mode}'", file=sys.stderr)
    sys.exit(1)


if __name__ == "__main__":
    main()
