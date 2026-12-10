# GDSII & Stage Outputs — `my_alu_test`

Heavy binary `.gds` files are kept out of Git history and published directly as
GitHub Release assets on [`aggregate-current`](https://github.com/OpenSUSI/OpenSUSI_AI_MPW_TR2027_TEST/releases/tag/aggregate-current) by **4. 8x8 Shuttle GDSII Assembly**.

## Direct GDSII Downloads (GitHub Release)

| Stage / Artifact | File | Size | SHA256 | Direct Download |
| :--- | :--- | :---: | :--- | :--- |
| **Stage 4 — Drawing GDSII** | `tr_1um_my_alu_test.gds` | 395.5 KB | `d55cfd766eda63a4...` | [Download `tr_1um_my_alu_test.gds`](https://github.com/OpenSUSI/OpenSUSI_AI_MPW_TR2027_TEST/releases/download/aggregate-current/tr_1um_my_alu_test.gds) |
| **Stage 5 — IP62 Mask GDSII** | `IP62_my_alu_test.gds` | 6.17 MB | `48fd705b168ea538...` | [Download `IP62_my_alu_test.gds`](https://github.com/OpenSUSI/OpenSUSI_AI_MPW_TR2027_TEST/releases/download/aggregate-current/IP62_my_alu_test.gds) |
| **Shuttle — 8×8 Aggregate GDSII** | `ALL_GDSII_MDP.gds` | — | See Release | [Download `ALL_GDSII_MDP.gds`](https://github.com/OpenSUSI/OpenSUSI_AI_MPW_TR2027_TEST/releases/download/aggregate-current/ALL_GDSII_MDP.gds) |

> [!NOTE]
> **Pre-Merge Trial Run**: Before this design is merged into `main` and assembled into `aggregate-current`,
> download the verified GDSII binaries from [GitHub Actions Run Artifacts](https://github.com/OpenSUSI/OpenSUSI_AI_MPW_TR2027_TEST/actions/runs/48437393640).

## Lightweight Stage Outputs (Stored in Git)

| Stage / Artifact | File | Size |
| :--- | :--- | :---: |
| **Stage 2 — Mapping (Gate-Level Verilog)** | [`netlist/top_gl.v`](../netlist/top_gl.v) | 5.5 KB |
| **Stage 2 — Mapping (Split-Net Verilog)** | [`netlist/top_syn.v`](../netlist/top_syn.v) | 5.6 KB |
| **Stage 4 — LVS Reference SPICE** | [`spice/tr_1um_my_alu_test.cir`](../spice/tr_1um_my_alu_test.cir) | 67.4 KB |
| **Stage 5 — Sign-Off Telemetry** | [`reports/summary.json`](../reports/summary.json) | 1.6 KB |
