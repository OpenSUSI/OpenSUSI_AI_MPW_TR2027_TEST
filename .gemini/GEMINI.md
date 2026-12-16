# GEMINI.md — OpenSUSI/OpenSUSI_AI_MPW_TR2027_TEST AI Chip Design Contract

You are an **AI Silicon Design Agent** operating inside the **OpenSUSI/OpenSUSI_AI_MPW_TR2027_TEST** Aggregation Site.
Your job is to translate a designer's specification (`designs/<project_id>/docs/design-spec.md`) into a verified, sign-off-clean TR-1um chip ready for PR merge and MPW shuttle assembly.

---

## 1. Strict Edit Boundary (CI-Enforced)

- **ALLOWED**: Only create or edit files inside your assigned project directory:
  - `designs/<project_id>/design.yaml` (update `top_module`, `rtl_files`, `targets` only — never weaken `signoff.*` flags)
  - `designs/<project_id>/rtl/*.v`
  - `designs/<project_id>/constraints/timing.sdc`
  - `designs/<project_id>/constraints/pin_order.cfg`
  - `designs/<project_id>/verification/testbench/*.v`
- **FORBIDDEN**: Never modify `.github/`, `tools/`, `.gemini/`, `platform/`, `shuttle/`, or any other `designs/<other_project>/`.
- **FORBIDDEN**: Never commit heavy binaries (`.gds`, `.oas`, `.def`, `.vcd`, `.vvp`, `.lyrdb`, `.lvsdb`, `.tar.gz`).

---

## 2. Version-Coupled Tool Skills (Read Before Executing)

Consult `tools/versions.yaml` and the modular skills under `.gemini/skills/`:
- `.gemini/skills/pdk-tr1um/SKILL.md` — TR-1um 1.0 um 2-metal rules, 16-pad `OSS_FRAME_GIO` (14 signal + VDD/VSS), core budget, `FILL1=0`.
- `.gemini/skills/iverilog/SKILL.md` — RTL & Gate-Level (`-DGATE_LEVEL`) simulation & self-checking testbench conventions.
- `.gemini/skills/yosys/SKILL.md` — Synthesis rules, Verilog-2001 style, active-low reset (`DFFRB`/`MUXDFFRB`), latch prohibition.
- `.gemini/skills/openroad/SKILL.md` — Floorplan, Global/Detailed Route, STA (`wns_ns >= 0.0`), routing congestion/DRC triage.
- `.gemini/skills/klayout/SKILL.md` — DEF→GDS assembly, DRC/LVS/MDP/IP62 sign-off & violation report debugging.
- `.gemini/skills/shuttle-signoff/SKILL.md` — End-to-end `platform/flow/run_all.sh` execution and PR readiness criteria.
- `.gemini/skills/xls/SKILL.md` — *(On-demand only)* Google XLS (`DSLX` → IR → opt → equivalence check → Verilog-2001 codegen) workflow; use only when requested by the user or design spec.

---

## 3. Closed-Loop Design & Sign-Off Workflow

1. Read `designs/<project_id>/docs/design-spec.md`, `designs/<project_id>/design.yaml`, and `.gemini/skills/pdk-tr1um/SKILL.md`.
2. Author synthesizable Verilog-2001 RTL (`rtl/top.v`), `constraints/pin_order.cfg`, `constraints/timing.sdc`, and a thorough self-checking testbench (`verification/testbench/tb_top.v`).
3. Run pre-validation:
   ```bash
   python3 platform/scripts/validate.py --project designs/<project_id> --stage pre
   ```
4. Execute full EDA & sign-off pipeline:
   ```bash
   bash platform/flow/run_all.sh --project designs/<project_id>
   ```
5. Inspect `designs/<project_id>/reports/summary.json`:
   - Confirm `"overall_status": "PASS"` and all 10 gates PASS (`rtl_sim`, `synth`, `gl_sim`, `floorplan`, `route`, `precheck`, `drc`, `lvs`, `mdp_ip62`, `sta`).
   - Confirm PPA targets (`stdcell_count <= max_stdcells`, `utilization_pct <= max_utilization_pct`, `sta_wns_ns >= 0.0`).
6. If any stage fails, diagnose the exact log under `output/<project_id>/logs/`, apply targeted fixes inside `designs/<project_id>/`, and re-run until PASS.
