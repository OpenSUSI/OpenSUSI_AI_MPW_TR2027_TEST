---
name: shuttle-signoff
description: End-to-end 10-gate sign-off execution, telemetry verification, and Pull Request readiness checklist for OpenSUSI_AI_MPW_TR2027_TEST.
tool: shuttle-signoff
tool_version: "1.0"
---

# Shuttle Sign-Off & PR Readiness Skill

## Full End-to-End Command
```bash
bash platform/flow/run_all.sh --project designs/<project_id>
```

This executes in order:
1. `verify_tool_versions.py` — Checks tool versions against `tools/versions.yaml`
2. `platform/flow/synth.sh` — `validate.py --stage pre` → RTL Sim → Yosys Synth → Gate-Level Sim
3. `platform/flow/floorplan.sh` — TR-1um 12-row vertically equalized placement (configurable via `design.floorplan`), 4 `TAP2` columns, `FILL3`/`FILL2` decap fill (`FILL1=0`)
4. `platform/flow/place_route.sh` — OpenROAD GRT → Guide Expansion → DRT (`0` DRC) → Full-Chip GDSII + LVS SPICE
5. `platform/flow/signoff.sh` — Precheck → KLayout DRC → Strict LVS → MDP & IP62 DRC → OpenSTA → `summary.json`
6. `validate.py --stage post` + `package.py` — Generates `output/<project_id>/package/<top_cell>_mpw_bundle.tar.gz` and Git-tracked `designs/<project_id>/submission.json`

## Mandatory Exit Criteria (Ready-for-Review PR)
Inspect `designs/<project_id>/reports/summary.json`:
- `"overall_status": "PASS"`
- All 10 gates `"PASS"`: `rtl_sim`, `synth`, `gl_sim`, `floorplan`, `route`, `precheck`, `drc`, `lvs`, `mdp_ip62`, `sta`
- `openroad_drc == 0`, `klayout_drc_errors == 0`, `lvs_match == true`, `ip62_drc_errors == 0`
- `sta_wns_ns >= 0.0`, `fill1_count == 0`
- `designs/<project_id>/submission.json` exists and records valid SHA256 digests
- Zero edits outside `designs/<project_id>/` and zero heavy binaries staged in Git.
