# Design Specification — `my_alu_test`

- **Issue**: #48
- **Designer**: @trigence
- **Shuttle**: `tr1um-mpw-2027test`
- **Target PDK**: `tr1um` (1.0 um CMOS, 2-Metal M1/M2, 5.0 V, 16-pad `OSS_FRAME_GIO` — 14 signal pads + VDD/VSS)
- **Top Module**: `top`
- **Top Cell**: `tr_1um_my_alu_test`
- **Target Clock**: 10.0 MHz (`100.0` ns period)

---

## Functional & Pinout Specification

#### Overview
Describe what your digital core does.

#### Pinout (`OSS_FRAME_GIO` — 16 Pins Fixed: `P8 = VSS`, `P16 = VDD`)
Edit signal names, directions (`IN` / `OUT` / `UNUSED`), and descriptions below:

| Pin | Edge | Signal | Direction | Description |
| :---: | :---: | :--- | :---: | :--- |
| `P1` | North | `clk` | `IN` | System clock |
| `P2` | North | `en` | `IN` | Enable (or `UNUSED`) |
| `P3` | West | `in_0` | `IN` | Input signal (or `UNUSED`) |
| `P4` | West | `in_1` | `IN` | Input signal (or `UNUSED`) |
| `P5` | West | `in_2` | `IN` | Input signal (or `UNUSED`) |
| `P6` | West | `in_3` | `IN` | Input signal (or `UNUSED`) |
| `P7` | South | `rst_n` | `IN` | Async active-low reset |
| `P8` | South | `VSS` | `POWER` | Ground (0.0 V, fixed) |
| `P9` | South | `UNUSED` | `UNUSED` | Optional signal |
| `P10` | South | `UNUSED` | `UNUSED` | Optional signal |
| `P11` | East | `out_0` | `OUT` | Output signal (or `UNUSED`) |
| `P12` | East | `out_1` | `OUT` | Output signal (or `UNUSED`) |
| `P13` | East | `out_2` | `OUT` | Output signal (or `UNUSED`) |
| `P14` | East | `out_3` | `OUT` | Output signal (or `UNUSED`) |
| `P15` | North | `UNUSED` | `UNUSED` | Optional signal |
| `P16` | North | `VDD` | `POWER` | Power supply (5.0 V, fixed) |

#### Verification Scenarios
1. Asynchronous active-low reset (`rst_n == 0`)
2. Core functional operations & edge cases

---

## References

TESTです。設計してください。
