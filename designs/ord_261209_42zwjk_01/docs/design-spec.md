# Design Specification — `uart_lite`

- **Issue**: #43
- **Designer**: @noritsuna
- **Shuttle**: `tr1um-mpw-2027test`
- **Target PDK**: `tr1um` (1.0 um CMOS, 2-Metal M1/M2, 5.0 V, 16-pad `OSS_FRAME_GIO` — 14 signal pads + VDD/VSS)
- **Top Module**: `UART_LITE`
- **Top Cell**: `tr_1um_uart_lite`
- **Target Clock**: 5.0 MHz (`200.0` ns period)

---

## Functional & Pinout Specification

#### Overview
Based on the reference URL, implement a simple UART (Universal Asynchronous Receiver Transmitter).
However, some specifications will be as follows:
- The inter-chip communication method is a "simple handshake method," not an "AXI interface based on the AXI4-Lite specification"
- The number of data bits per character is fixed at 8 bits
- The parity bit setting is fixed at "none"
- The baud rate is fixed at 4800 bps

#### Pinout (`OSS_FRAME_GIO` — 16 Pins Fixed: `P8 = VSS`, `P16 = VDD`)
| Pin | Edge | Signal | Direction | Description |
| :---: | :---: | :--- | :---: | :--- |
| `P1` | North | `clk` | `IN` | System clock |
| `P2` | North | `en` | `IN` | Enable (or `UNUSED`) |
| `P3` | West | `UART TX` | `IN` | Send UART Data |
| `P4` | West | `UART RX` | `IN` | Receive UART Data |
| `P5` | West | `UNUSED` | `UNUSED` | `UNUSED` |
| `P6` | West | `UNUSED` | `UNUSED` | `UNUSED` |
| `P7` | South | `rst_n` | `IN` | Async active-low reset |
| `P8` | South | `VSS` | `POWER` | Ground (0.0 V, fixed) |
| `P9` | South | `tx_data` | `IN` | Receive data transmitted from other chips |
| `P10` | South | `tx_ready` | `IN` | Notifies that it is ready to transmit data from other chips |
| `P11` | East | `tx_busy` | `OUT` | Notifies that data from another chip is being transmitted |
| `P12` | East | `rx_data` | `OUT` | Send received data to another chip |
| `P13` | East | `rx_done` | `OUT` | Notify other chips that the reception of data has been completed |
| `P14` | East | `rx_error` | `OUT` | Notify other chips that a reception error has occurred |
| `P15` | North | `UNUSED` | `UNUSED` | Optional signal |
| `P16` | North | `VDD` | `POWER` | Power supply (5.0 V, fixed) |

#### Verification Scenarios
1. Asynchronous active-low reset (`rst_n == 0`)
2. Core functional operations & edge cases

---

## References

https://www.amd.com/ja/products/adaptive-socs-and-fpgas/intellectual-property/axi_uartlite.html#tabs-f965ecdd6e-item-b724668810-tab
