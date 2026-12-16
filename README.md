# OpenSUSI/OpenSUSI_AI_MPW_TR2027_TEST

**English** | [日本語](./README.ja.md)

**Aggregation-Site-First AI Chip Design & MPW Shuttle Platform (TR-1um 1.0 µm Test Shuttle)**

This repository is the **single entry point** for the `OpenSUSI_AI_MPW_TR2027_TEST` shuttle, combining the **OpenSUSI × Google Aggregation-Site AI architecture** (`agy` headless CLI via keyless GCP WIF / ADC) with the official **8×8 TR-1um MPW reticle assembly flow** (`OpenSUSI/TR-1um` `v2.2701.0`, pinned `ghcr.io/opensusi/opensusi-eda:v0.5.0`).

---

## MPW Shuttle Layout Overview (8×8 Reticle = 20 mm × 20 mm)

Click any tile in the interactive SVG map below to open the corresponding design directory (or start a new chip design Issue on an open slot):

![MPW Layout](./USERS.svg)

- Detailed participant & coordinate table: [USERS.md](./USERS.md)
- Latest assembled 8×8 reticle & per-chip GDSII downloads: [`aggregate-current` Release](https://github.com/OpenSUSI/OpenSUSI_AI_MPW_TR2027_TEST/releases/tag/aggregate-current) (`ALL_GDSII_MDP.gds`, `tr_1um_<project_id>.gds`, `IP62_<project_id>.gds`)

---

## Two Supported Submission Routes

Both routes require a confirmed OpenSUSI order submitted via **https://www.opensusi.org/mpw-submission** and unify cleanly under `designs/ord_<order_id>/` (zero `project_id` collisions; pre-deadline resubmissions replace the same `order_id` cleanly without consuming extra slots):

1. **Method 1 — Custom GDSII (Default / Template)**:
   - Design RTL or full-custom/analog circuits in your own repository created from [`OpenSUSI/TR-1um_MPW_template_2027`](https://github.com/OpenSUSI/TR-1um_MPW_template_2027).
   - Submit your passing GitHub Actions Run URL (containing `GDSII_MDP` and optional `GDSII_drawing`) on **https://www.opensusi.org/mpw-submission**.
2. **Method 2 — AI-Assisted Design (Optional / GitHub Issue)**:
   - Select **AI Assisted** on **https://www.opensusi.org/mpw-submission** to activate your confirmed order for GitHub Issue AI design.
   - Open a **`New TR-1um Chip Design`** Issue (`chip-design` label) on this repository; iterate by commenting `/agy <instruction>` on the Issue.
   - Once all 10 sign-off gates pass (`summary.json` = `PASS`) and you have inspected the stage artifacts / GDSII, select the passing Issue on **https://www.opensusi.org/mpw-submission** and click **Submit**.

---

## AI-Agent Usage Limits: DryRun vs. Production

AI design execution (`1. AI Chip Design`) is gated by confirmed orders and separated between **DryRun** (verification/trial shuttle) and **Production** (fabrication shuttle).

| Policy / Guardrail | DryRun Shuttle (`shuttle.dry_run: true`) | Production Shuttle (`shuttle.dry_run: false`) | Enforced By |
| :--- | :--- | :--- | :--- |
| **Access Eligibility** | Confirmed DryRun order (`orderId` + `couponCode`, auto-confirmed on application) | Confirmed Production order only *(quotations `applied` & 10-day grace `reserved` grant no access)* | OpenSUSI MPW Portal |
| **AI Runs per Day (JST, per slot)** | **3 runs / day** | **10 runs / day** | OpenSUSI MPW Portal (Firestore) |
| **Total AI Runs (per slot)** | **10 runs total** | **Unlimited** *(daily cap applies)* | OpenSUSI MPW Portal (Firestore) |
| **Stage 0 (`AI_trials`) Inner EDA Trials** | **Max 3 trials / run** | **Max 8 trials / run** | `tools/versions.yaml` & `run_agy_cli.py` |
| **Stage 0 (`AI_trials`) Timeout** | **12 min** (`900 s` watchdog) | **25 min** (`1800 s` watchdog) | `tools/versions.yaml` & `run_agy_cli.py` |
| **Per-Run Token Budget** | **2,000,000 tokens / run** | **2,000,000 tokens / run** | `tools/versions.yaml` (`max_total_tokens`) |
| **63-Tile Reticle Capacity** | Verification only (no fab); wraps to Tile 1 past 63 tiles | Strict 63-tile cap *(pre-deadline resubmission of existing `order_id` allowed)* | `shuttle/shuttle.yaml` & `shuttle_slots.py` |
| **Order PR Merge Policy** | `auto_merge_orders: true` (zero-touch E2E after 3 checks PASS) | Configurable (`false` for manual review or `true`) | `shuttle/shuttle.yaml` |

> [!NOTE]
> Per-shuttle AI availability (`allow_ai_issue`) and daily/total quotas are dynamically managed in OpenSUSI MPW Portal without redeployment. Stage 0 inner limits are pinned in [tools/versions.yaml](./tools/versions.yaml).

---

## Automated Workflows & 6-Stage AI Pipeline

| Workflow | File | Role |
| :--- | :--- | :--- |
| **1. AI Chip Design** | `.github/workflows/01-design-agent.yml` | Runs the 6-stage pipeline on `design/issue-<N>-<slug>` when a `chip-design` Issue is opened or receives a `/agy <instruction>` comment |
| **2. Order Submission (Wix -> PR)** | `.github/workflows/01c-promote-order.yml` | Triggered by `https://www.opensusi.org/mpw-submission` to promote a PASS AI Issue or Custom GDSII Run URL into a formal `order/ord_<id>` PR |
| **3. PR Verification & Sign-Off** | `.github/workflows/02-pr-signoff.yml` | Branch-protected PR gates: `path-governance`, `entitlement-check` (`firestore_strict`), and deterministic `cleanroom-signoff` |
| **4. 8x8 Shuttle GDSII Assembly** | `.github/workflows/03-shuttle-assemble.yml` | Assembles Tile 0 (`IP62_wladek60.gds` TEG), placed user dies (corner logos + XY marks), and `GDSII_FILL.gds` into `ALL_GDSII_MDP.gds` and publishes the `aggregate-current` Release |

### 6-Stage Breakdown of `1. AI Chip Design`
- **Stage 0 — `AI_trials`** (`_stage-0-ai-trials.yml`): Runs headless `agy` (`gemini-4-neon`, keyless GCP WIF / ADC) inside a fresh `opensusi-eda:v0.5.0` container guided by `AGENTS.md`, `tools/versions.yaml`, and modular `.agents/skills/<tool>/SKILL.md`. *(Optional on-demand **Google XLS** `v0.0.0-11466-gcce2140a2` is also bundled in `opensusi-eda:v0.5.0` for DSLX HLS when explicitly instructed by the user or AI agent; see [`.agents/skills/xls/SKILL.md`](./.agents/skills/xls/SKILL.md).)*
- **Stage 1 — `RTL_sim`** (`_stage-1-rtl-sim.yml`): Air-gapped (`--network=none`) schema/pinout pre-validation and `iverilog` RTL simulation.
- **Stage 2 — `Mapping`** (`_stage-2-mapping.yml`): Air-gapped `Yosys` synthesis / TR-1um stdcell mapping and post-mapping gate-level simulation.
- **Stage 3 — `PnR`** (`_stage-3-pnr.yml`): Air-gapped `tr1um_place` 12-row floorplan/placement and `OpenROAD` global/detailed routing.
- **Stage 4 — `GDSII`** (`_stage-4-gdsii.yml`): Air-gapped `KLayout` DEF→GDS assembly and hierarchical LVS reference SPICE generation.
- **Stage 5 — `Verification`** (`_stage-5-verification.yml`): Air-gapped MPW Precheck (`FILL1=0`), Full-Chip DRC, Strict LVS, MDP/IP62 Mask DRC, OpenSTA, artifact export, and Scorecard reporting.

---

## Per-Design Outputs (`designs/<project_id>/` & Release Links)

Heavy binary `.gds` files are blocked from Git history (`.gitignore` + `check_pr_policy.py`) and published via GitHub Actions Artifacts and the [`aggregate-current`](https://github.com/OpenSUSI/OpenSUSI_AI_MPW_TR2027_TEST/releases/tag/aggregate-current) Release:

- **AI-Assisted (`ai_issue` / RTL) designs**:
  - `rtl/`, `constraints/`, `verification/testbench/`, `docs/design-spec.md`, `design.yaml`
  - `netlist/<top>_gl.v` & `<top>_syn.v` (Stage 2 mapped Verilog netlists)
  - `spice/tr_1um_<project_id>.cir` (Stage 4 LVS reference SPICE)
  - `reports/summary.json` (10-gate sign-off & PPA telemetry)
  - `gds/README.md` (1-click direct download links to `tr_1um_<project_id>.gds`, `IP62_<project_id>.gds`, and `ALL_GDSII_MDP.gds` on `aggregate-current`)
- **Template Custom GDSII (`custom_url`) designs**:
  - `design.yaml`, `docs/design-spec.md`, `submission.json` (source Actions Run URL), and `gds/README.md` (1-click direct links to normalized `IP62_<project_id>.gds` / `tr_1um_<project_id>.gds` on `aggregate-current`).

---

## Local Verification Quickstart

```bash
# 1. Pre-validate schema & 16-pin OSS_FRAME_GIO pinout
python3 platform/scripts/validate.py --project designs/poc_alu4 --stage pre

# 2. Run full 10-gate RTL-to-GDS + Sign-Off + IP62 MDP pipeline
bash platform/flow/run_all.sh --project designs/poc_alu4

# 3. Assemble official 8x8 TR-1um MPW shuttle GDSII + USERS.svg + USERS.md
klayout -b -r platform/scripts/assemble_shuttle.py
```

Local outputs (gitignored under `output/`):
- Individual Drawing GDSII: `output/<project_id>/gds/tr_1um_<project_id>.gds`
- Individual IP62 Mask GDSII: `output/<project_id>/gds/IP62_<project_id>.gds`
- Full 8×8 Shuttle Reticle GDSII: `output/shuttle/ALL_GDSII_MDP.gds`
