# Design Specification — `c4003`

- **Issue**: #26
- **Designer**: @jun1okamura
- **Shuttle**: `tr1um-mpw-2027test`
- **Target PDK**: `tr1um` (1.0 um CMOS, 2-Metal M1/M2, 5.0 V, 16-pad `OSS_FRAME_GIO` — 14 signal pads + VDD/VSS)
- **Top Module**: `top`
- **Top Cell**: `tr_1um_c4003`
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
| `P2` | North | `din` | `IN` | Din ) |
| `P3` | West | `q_0` | `OUT` | output signal |
| `P4` | West | `q_1` | `OUT` | output signal  |
| `P5` | West | `q_2` | `OUT` | output signal |
| `P6` | West | `q_3` | `OUT` | output signal |
| `P7` | South | `q_4` | `OUT` |  output signal |
| `P8` | South | `VSS` | `POWER` | Ground (0.0 V, fixed) |
| `P9` | South | `q_5` | `OUT` |  output signal |
| `P10` | South | `q_6` | `OUT` |  output signal |
| `P11` | East | `q_7` | `OUT` |  output signal  |
| `P12` | East | `q_8` | `OUT` | output signal |
| `P13` | East | `q_9` | `OUT` | output signal |
| `P14` | East | `out` | `OUT` | Serial output  |
| `P15` | North | `ein` | `IN` | Enable IN |
| `P16` | North | `VDD` | `POWER` | Power supply (5.0 V, fixed) |

#### Verification Scenarios
1. Core functional operations & edge cases

---

## References

[4003.pdf](https://github.com/user-attachments/files/35849430/4003.pdf)
