#!/usr/bin/env python3
"""
Shared MPW Shuttle Slot Resolution, DryRun Wrap-Around, and Capacity Gate.

Follows the official OpenSUSI_MPW_TR2027_TEST specification:
  - dry_run: true  -> once raw submission_sequence values exceed grid user-tile
                      capacity (e.g. 63 on an 8x8 reticle with 1 TEG tile),
                      placement wraps back around to tile 1 via:
                        effective_seq = ((raw_seq - 1) % max_user_tiles) + 1
                      When two submissions land on the same effective tile, the
                      one with the larger (more recent) raw sequence wins and
                      supersedes the earlier dry-run submission.
  - dry_run: false -> production behavior: rejects submissions once user-tile
                      capacity is full (enforced at both PR gate and assembly).
                      Pre-deadline resubmissions of an already-merged project_id
                      are permitted since they do not consume a new tile.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from config_loader import load_shuttle, load_yaml


def is_dry_run(shuttle_cfg: dict[str, Any]) -> bool:
    """Return True if shuttle is configured for DryRun wrap-around mode (default False)."""
    sec = shuttle_cfg.get("shuttle") or {}
    if "dry_run" in sec:
        return bool(sec["dry_run"])
    if "dryRun" in sec:
        return bool(sec["dryRun"])
    if "dry_run" in shuttle_cfg:
        return bool(shuttle_cfg["dry_run"])
    if "dryRun" in shuttle_cfg:
        return bool(shuttle_cfg["dryRun"])
    return False


def get_max_user_tiles(shuttle_cfg: dict[str, Any]) -> int:
    """Compute maximum available user tiles on the reticle (grid_cols * grid_rows - TEG)."""
    ret = shuttle_cfg.get("reticle") or {}
    gx = int(ret.get("grid_cols", 8))
    gy = int(ret.get("grid_rows", 8))
    teg_count = 1 if ret.get("teg_gds") else 0
    grid_user_cap = (gx * gy) - teg_count
    declared = ret.get("max_slots")
    if declared is not None:
        return min(grid_user_cap, int(declared))
    return grid_user_cap


def _read_submission_meta(project_dir: Path) -> dict[str, Any]:
    sub_p = project_dir / "submission.json"
    if not sub_p.is_file():
        return {}
    try:
        data = json.loads(sub_p.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def collect_merged_slots(root: Path) -> list[dict[str, Any]]:
    """
    Collect all merged user designs in deterministic submission_sequence order:
      1. Explicit `status: merged` entries from `shuttle/allocation.yaml`.
      2. Any additional merged projects under `designs/<id>/design.yaml` not yet
         listed in `allocation.yaml` (e.g. merged order PRs), ordered by
         `submission_sequence` (if recorded in submission.json), then
         `generated_at_utc`, then `project_id`, assigned consecutive sequences.
    """
    alloc_path = root / "shuttle/allocation.yaml"
    alloc = load_yaml(alloc_path) if alloc_path.is_file() else {}

    slots: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    max_seq = 0

    raw_alloc = [
        s for s in (alloc.get("slots") or [])
        if isinstance(s, dict) and s.get("status") == "merged" and str(s.get("project_id") or "").strip()
    ]
    for s in sorted(raw_alloc, key=lambda x: int(x.get("submission_sequence", 0))):
        pid = str(s["project_id"]).strip()
        seq = int(s["submission_sequence"])
        if pid in seen_ids:
            continue
        seen_ids.add(pid)
        max_seq = max(max_seq, seq)
        slots.append(
            {
                "submission_sequence": seq,
                "project_id": pid,
                "status": "merged",
                "source": "allocation.yaml",
            }
        )

    designs_dir = root / "designs"
    if designs_dir.is_dir():
        extra: list[tuple[int, str, str, int | None]] = []
        for child in sorted(designs_dir.iterdir(), key=lambda p: p.name):
            if not child.is_dir() or child.name.startswith("."):
                continue
            pid = child.name
            if pid in seen_ids or not (child / "design.yaml").is_file():
                continue
            sub = _read_submission_meta(child)
            raw_sub_seq = sub.get("submission_sequence") or sub.get("submissionSequence")
            explicit_seq: int | None = None
            if raw_sub_seq is not None and str(raw_sub_seq).strip():
                try:
                    explicit_seq = int(str(raw_sub_seq).strip())
                except ValueError:
                    explicit_seq = None
            ts = str(sub.get("generated_at_utc") or "")
            has_seq_rank = 0 if explicit_seq is not None else 1
            extra.append((has_seq_rank, ts, pid, explicit_seq))

        extra.sort(key=lambda item: (item[0], item[3] or 0, item[1], item[2]))
        for _, _, pid, explicit_seq in extra:
            if explicit_seq is not None and explicit_seq > 0:
                seq = explicit_seq
            else:
                max_seq += 1
                seq = max_seq
            max_seq = max(max_seq, seq)
            seen_ids.add(pid)
            slots.append(
                {
                    "submission_sequence": seq,
                    "project_id": pid,
                    "status": "merged",
                    "source": "designs_auto",
                }
            )

    return sorted(slots, key=lambda s: int(s["submission_sequence"]))


def resolve_tile_slots(
    slots: list[dict[str, Any]],
    max_user_tiles: int,
    dry_run: bool,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """
    Resolve raw merged slots into concrete user tile placements (1..max_user_tiles).

    Returns:
      (placed_slots, superseded_slots)
      Each entry in placed_slots contains:
        - project_id
        - effective_sequence (1..max_user_tiles)
        - raw_sequence (original submission_sequence)
        - submission_sequence (alias of effective_sequence)
    """
    if max_user_tiles <= 0:
        raise RuntimeError(f"No user tile slots available on reticle (max_user_tiles={max_user_tiles})")

    if not dry_run:
        seen_seq: dict[int, str] = {}
        placed: list[dict[str, Any]] = []
        for s in sorted(slots, key=lambda x: int(x["submission_sequence"])):
            raw_seq = int(s["submission_sequence"])
            pid = str(s["project_id"]).strip()
            if raw_seq <= 0:
                raise RuntimeError(f"Invalid submission_sequence={raw_seq} for project '{pid}'")
            if raw_seq in seen_seq:
                raise RuntimeError(
                    f"Duplicate submission_sequence={raw_seq} for projects '{seen_seq[raw_seq]}' and '{pid}'"
                )
            if raw_seq > max_user_tiles:
                raise RuntimeError(
                    f"Shuttle reticle capacity exceeded: submission_sequence={raw_seq} > "
                    f"max_user_tiles={max_user_tiles} (project='{pid}'; production dry_run=false forbids wrap-around)"
                )
            seen_seq[raw_seq] = pid
            placed.append(
                {
                    **s,
                    "project_id": pid,
                    "raw_sequence": raw_seq,
                    "effective_sequence": raw_seq,
                    "submission_sequence": raw_seq,
                }
            )
        if len(placed) > max_user_tiles:
            raise RuntimeError(
                f"Shuttle reticle capacity exceeded: {len(placed)}/{max_user_tiles} user tiles "
                "(production dry_run=false forbids wrap-around)"
            )
        return placed, []

    # dry_run == True: wrap around to tile 1..max_user_tiles (latest raw_seq wins)
    best_raw_by_slot: dict[int, int] = {}
    best_slot_by_effective: dict[int, dict[str, Any]] = {}
    superseded: list[dict[str, Any]] = []

    for s in sorted(slots, key=lambda x: int(x["submission_sequence"])):
        raw_seq = int(s["submission_sequence"])
        pid = str(s["project_id"]).strip()
        if raw_seq <= 0:
            raise RuntimeError(f"Invalid submission_sequence={raw_seq} for project '{pid}'")

        effective_seq = ((raw_seq - 1) % max_user_tiles) + 1
        entry = {
            **s,
            "project_id": pid,
            "raw_sequence": raw_seq,
            "effective_sequence": effective_seq,
            "submission_sequence": effective_seq,
        }

        if effective_seq not in best_raw_by_slot or raw_seq > best_raw_by_slot[effective_seq]:
            if effective_seq in best_slot_by_effective:
                prev = best_slot_by_effective[effective_seq]
                superseded.append(prev)
                print(
                    f"dryRun: tile slot {effective_seq} reassigned from "
                    f"{prev['project_id']} (seq={prev['raw_sequence']}) "
                    f"to {pid} (seq={raw_seq})"
                )
            best_raw_by_slot[effective_seq] = raw_seq
            best_slot_by_effective[effective_seq] = entry
        else:
            superseded.append(entry)

    placed = [best_slot_by_effective[k] for k in sorted(best_slot_by_effective)]
    return placed, superseded


def list_base_merged_projects(root: Path, base_ref: str = "origin/main") -> set[str]:
    """
    Collect project IDs already merged on `base_ref` (both `shuttle/allocation.yaml`
    and `designs/<id>/design.yaml` present in `base_ref`).
    """
    existing: set[str] = set()

    alloc_path = root / "shuttle/allocation.yaml"
    if alloc_path.is_file():
        alloc = load_yaml(alloc_path)
        for s in alloc.get("slots") or []:
            if isinstance(s, dict) and s.get("status") == "merged":
                pid = str(s.get("project_id") or "").strip()
                if pid:
                    existing.add(pid)

    if base_ref:
        try:
            out = subprocess.check_output(
                ["git", "-C", str(root), "ls-tree", "-r", "--name-only", base_ref, "designs"],
                text=True,
                stderr=subprocess.DEVNULL,
            )
            for line in out.splitlines():
                parts = Path(line.strip()).parts
                if len(parts) == 3 and parts[0] == "designs" and parts[2] == "design.yaml":
                    existing.add(parts[1])
            return existing
        except Exception:
            pass

    designs_dir = root / "designs"
    if designs_dir.is_dir():
        for child in designs_dir.iterdir():
            if child.is_dir() and (child / "design.yaml").is_file():
                existing.add(child.name)
    return existing


def check_capacity_for_pr(
    root: Path,
    pr_project_id: str,
    base_ref: str = "origin/main",
) -> tuple[bool, str]:
    """
    Check whether a design PR for `pr_project_id` is within shuttle reticle capacity.
    - dry_run=True  -> always allowed (wrap-around enabled at assembly time)
    - dry_run=False -> allowed if `pr_project_id` is already merged (resubmission)
                       or if existing merged projects < max_user_tiles; otherwise FAIL.
    """
    shuttle = load_shuttle(root)
    dry_run = is_dry_run(shuttle)
    max_user_tiles = get_max_user_tiles(shuttle)
    existing = list_base_merged_projects(root, base_ref=base_ref)

    if dry_run:
        return (
            True,
            f"DryRun mode enabled (existing={len(existing)}/{max_user_tiles}; wrap-around active if full).",
        )

    if pr_project_id in existing:
        return (
            True,
            f"Production resubmission allowed for existing merged project '{pr_project_id}' "
            f"({len(existing)}/{max_user_tiles} slots used).",
        )

    if len(existing) >= max_user_tiles:
        return (
            False,
            f"Shuttle reticle is full ({len(existing)}/{max_user_tiles} user tiles occupied; "
            f"production dry_run=false rejects new submission '{pr_project_id}').",
        )

    return (
        True,
        f"Production capacity OK ({len(existing) + 1}/{max_user_tiles} user tiles after merge).",
    )
