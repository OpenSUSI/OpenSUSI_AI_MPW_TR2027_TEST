# GDSII & Stage Outputs — `uart_lite`

Heavy binary `.gds` files are kept out of Git history and published directly as
GitHub Release assets on [`aggregate-current`](https://github.com/OpenSUSI/OpenSUSI_AI_MPW_TR2027_TEST/releases/tag/aggregate-current) by **4. 8x8 Shuttle GDSII Assembly**.

## Direct GDSII Downloads (GitHub Release)

| Stage / Artifact | File | Size | SHA256 | Direct Download |
| :--- | :--- | :---: | :--- | :--- |
| **Stage 4 — Drawing GDSII** | `tr_1um_uart_lite.gds` | 869.0 KB | `7d5abd0591f73ed7...` | [Download `tr_1um_uart_lite.gds`](https://github.com/OpenSUSI/OpenSUSI_AI_MPW_TR2027_TEST/releases/download/aggregate-current/tr_1um_uart_lite.gds) |
| **Stage 5 — IP62 Mask GDSII** | `IP62_uart_lite.gds` | 7.01 MB | `b003abe9c37128d4...` | [Download `IP62_uart_lite.gds`](https://github.com/OpenSUSI/OpenSUSI_AI_MPW_TR2027_TEST/releases/download/aggregate-current/IP62_uart_lite.gds) |
| **Shuttle — 8×8 Aggregate GDSII** | `ALL_GDSII_MDP.gds` | — | See Release | [Download `ALL_GDSII_MDP.gds`](https://github.com/OpenSUSI/OpenSUSI_AI_MPW_TR2027_TEST/releases/download/aggregate-current/ALL_GDSII_MDP.gds) |

> [!NOTE]
> **Pre-Merge Trial Run**: Before this design is merged into `main` and assembled into `aggregate-current`,
> download the verified GDSII binaries from [GitHub Actions Run Artifacts](https://github.com/OpenSUSI/OpenSUSI_AI_MPW_TR2027_TEST/actions/runs/48220836649).

## Lightweight Stage Outputs (Stored in Git)

| Stage / Artifact | File | Size |
| :--- | :--- | :---: |
| **Stage 2 — Mapping (Gate-Level Verilog)** | [`netlist/UART_LITE_gl.v`](../netlist/UART_LITE_gl.v) | 29.5 KB |
| **Stage 2 — Mapping (Split-Net Verilog)** | [`netlist/UART_LITE_syn.v`](../netlist/UART_LITE_syn.v) | 31.0 KB |
| **Stage 4 — LVS Reference SPICE** | [`spice/tr_1um_uart_lite.cir`](../spice/tr_1um_uart_lite.cir) | 63.7 KB |
| **Stage 5 — Sign-Off Telemetry** | [`reports/summary.json`](../reports/summary.json) | 1.6 KB |
