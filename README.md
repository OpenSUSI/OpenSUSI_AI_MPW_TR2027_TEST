# OpenSUSI/TR-1um_MPW_2027TEST

**Aggregation-Site-First AI Chip Design & MPW Shuttle Platform (TR-1um 1.0 µm Test Shuttle)**

This repository is the **single entry point** for the `TR-1um_MPW_2027TEST` shuttle, implementing the OpenSUSI × Google Aggregation-Site architecture:

1. **No template cloning** — this Aggregation Site is the entry point.
2. **Open a GitHub Issue** using the `New TR-1um Chip Design` form to create a chip project.
3. **Automated branch creation** (`01-design-agent.yml`) creates `design/issue-<N>-<project_id>` and scaffolds `designs/<project_id>/`.
4. **Remote Gemini on GCP Cloud Batch** runs headless Gemini CLI (Vertex AI) alongside pinned EDA tools to design, simulate, place, route, and sign off the chip.
5. **Version-coupled tool governance**: pinned versions in `tools/versions.yaml` paired with modular per-tool skills in `.gemini/skills/<tool>/SKILL.md`.
6. **Automated Pull Request & Clean-Room Sign-Off** (`02-pr-signoff.yml`): path-governance, non-AI 10-gate rebuild, and shuttle slot entitlement check (`mock_pass` in Phase 1; Wix EC + Firestore in Phase 2).
7. **Merge → Shuttle Assembly** (`03-shuttle-assemble.yml`): merged designs in `shuttle/allocation.yaml` are assembled into the full `TR1UM_MPW_2027TEST` reticle GDSII.

---

## Repository Layout

```text
TR-1um_MPW_2027TEST/
├── .github/
│   ├── CODEOWNERS
│   ├── ISSUE_TEMPLATE/new-chip-design.yml
│   └── workflows/
│       ├── 01-design-agent.yml        # Issue / /gemini -> Branch -> GCP Gemini -> PR
│       ├── 02-pr-signoff.yml          # Path check + Clean-Room Sign-Off + Entitlement
│       └── 03-shuttle-assemble.yml    # Merge -> Shuttle reticle GDSII assembly
├── tools/versions.yaml                # Pinned container digest, EDA tools & TR-1um PDK
├── .gemini/
│   ├── GEMINI.md                      # Shuttle-wide AI contract
│   └── skills/<tool>/SKILL.md         # iverilog, yosys, openroad, klayout, pdk-tr1um, shuttle-signoff
├── platform/                          # OpenSUSI-managed immutable flow & TR-1um PDK
│   ├── flow/                          # synth.sh, floorplan.sh, place_route.sh, signoff.sh, run_all.sh
│   ├── scripts/                       # Multi-project EDA, validation, entitlement & shuttle scripts
│   └── pdk/
│       ├── tr1um/                     # Git submodule: OpenSUSI/TR-1um (dev)
│       └── profiles/                  # tr1um.yaml & TR-1um digital collateral
├── shuttle/
│   ├── shuttle.yaml                   # Shuttle config (PDK=tr1um, entitlement.mode=mock_pass)
│   ├── participants.yaml              # Approved participants for auto-triggering GCP jobs
│   └── allocation.yaml                # 2x2 reticle slot map (S0..S3)
└── designs/
    └── poc_alu4/                      # Verified reference TR-1um design (Slot S0)
```

---

## Local Verification Quickstart (macOS / Linux / EDA Container)

```bash
# 1. Pre-validate a project
python3 platform/scripts/validate.py --project designs/poc_alu4 --stage pre

# 2. Run full 10-gate RTL-to-GDS + Sign-Off pipeline
bash platform/flow/run_all.sh --project designs/poc_alu4

# 3. Check PR entitlement gate (Phase 1: mock_pass)
python3 platform/scripts/check_entitlement.py --project designs/poc_alu4 --pr-number 1

# 4. Assemble merged designs into the TR-1um MPW shuttle reticle GDSII
klayout -b -r platform/scripts/assemble_shuttle.py
```

---

## Roadmap

- **Phase 1 (Current — Payment-Free E2E)**: `entitlement.mode: mock_pass` in `shuttle/shuttle.yaml`. Proves Issue → Branch → Remote GCP Gemini → PR → Clean-Room Sign-Off → Merge → Shuttle GDSII on `TR-1um`.
- **Phase 2 (Wix EC Commercial Gate — Plan A)**: Connect OpenSUSI Wix Store webhooks → Cloud Run + Firestore slot ledger + GitHub OAuth Claim Portal, and flip `entitlement.mode: firestore_strict`.
