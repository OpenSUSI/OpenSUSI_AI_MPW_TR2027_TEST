# OpenSUSI/OpenSUSI_AI_MPW_TR2027_TEST

**Aggregation-Site-First AI Chip Design & MPW Shuttle Platform (TR-1um 1.0 µm Test Shuttle)**

This repository is the **single entry point** for the `OpenSUSI_AI_MPW_TR2027_TEST` shuttle, combining the **OpenSUSI × Google Aggregation-Site AI architecture** with the official **8×8 TR-1um MPW reticle assembly flow** from `OpenSUSI/OpenSUSI_MPW_TR2026`.

---

## MPW Shuttle Layout Overview (8×8 Reticle = 20 mm × 20 mm)

Click any tile in the interactive SVG map below to open the corresponding design directory (or start a new chip design Issue on an open slot):

![MPW Layout](./USERS.svg)

👉 Detailed participant & coordinate table: [USERS.md](./USERS.md)

---

## End-to-End 7-Step Flow

1. **Aggregation Site Entry** — no template repository cloning.
2. **Open a GitHub Issue** (`New TR-1um Chip Design` form) with your chip spec.
3. **Auto Branch Workflow** (`01-design-agent.yml`) creates `design/issue-<N>-<project_id>` and scaffolds `designs/<project_id>/`.
4. **Remote Gemini on GCP Cloud Batch** runs headless Gemini CLI (Vertex AI) alongside pinned TR-1um EDA tools.
5. **Pinned Tool Governance** — `tools/versions.yaml` paired with modular per-tool `.gemini/skills/<tool>/SKILL.md`.
6. **Auto PR & Clean-Room Sign-Off** (`02-pr-signoff.yml`) — path governance, non-AI 10-gate rebuild, and shuttle entitlement check (`mock_pass` in Phase 1; Wix EC + Firestore in Phase 2).
7. **Merge → 8×8 Shuttle Assembly** (`03-shuttle-assemble.yml`) — assembles Tile 0 (`IP62_wladek60.gds` TEG), Tiles 1..N (user IP62 MDP GDS + corner logos + XY marks), and open slots (`GDSII_FILL.gds`) into `output/shuttle/ALL_GDSII_MDP.gds`, updating `USERS.svg` & `USERS.md`.

---

## Local Verification Quickstart

```bash
# 1. Run full 10-gate RTL-to-GDS + Sign-Off + IP62 MDP pipeline
bash platform/flow/run_all.sh --project designs/poc_alu4

# 2. Check PR entitlement gate (Phase 1: mock_pass)
python3 platform/scripts/check_entitlement.py --project designs/poc_alu4 --pr-number 1

# 3. Assemble official 8x8 TR-1um MPW shuttle GDSII + USERS.svg + USERS.md
/Applications/klayout.app/Contents/MacOS/klayout -b -r platform/scripts/assemble_shuttle.py
```

Outputs:
- Individual chip GDSII: `output/<project_id>/gds/tr_1um_<project_id>.gds`
- Individual IP62 MDP GDSII: `output/<project_id>/gds/IP62_<project_id>.gds`
- Full 8×8 Shuttle Reticle GDSII: `output/shuttle/ALL_GDSII_MDP.gds`
