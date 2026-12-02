# Design Specification — `spi_tx4`

- **Issue**: #7
- **Designer**: @jun1okamura
- **Shuttle**: `tr1um-mpw-2027test`
- **Target PDK**: `tr1um` (1.0 um CMOS, 2-Metal M1/M2, 5.0 V, 16-pad `OSS_FRAME_GIO` — 14 signal pads + VDD/VSS)
- **Top Module**: `top`
- **Top Cell**: `tr_1um_spi_tx4`
- **Target Clock**: 10.0 MHz (`100.0` ns period)

---

## Functional & Pinout Specification

#### Overview
Synchronous 4-bit SPI Master Transmitter operating in SPI Mode 0 (CPOL=0, CPHA=0) with SCLK = clk / 2. Designed for OpenSUSI TR-1um (`OSS_FRAME_GIO`).

#### Ports (12 scalar signals total <= 14 limit)
- `clk` (IN): System clock (10 MHz, 100 ns period)
- `rst_n` (IN): Asynchronous active-low reset
- `start` (IN): Active-high transfer trigger (sampled when `busy == 0`; ignored while `busy == 1`)
- `tx_data[3:0]` (IN, 4 bits): 4-bit parallel transmit word (latched on `start` when idle, shifted out MSB-first: bit 3 -> bit 2 -> bit 1 -> bit 0)
- `sclk` (OUT): SPI clock (idle 0; toggles every system clock cycle while transferring, giving 4 rising edges per 4-bit frame)
- `mosi` (OUT): Serial data output (MSB-first; stable before each rising edge of `sclk`, shifts on falling edge of `sclk`, 0 when idle)
- `cs_n` (OUT): Active-low chip select (1 when idle, 0 while transferring)
- `busy` (OUT): High (1) during active transfer, 0 when idle
- `done` (OUT): Single-cycle pulse (1 for one `clk` cycle) immediately when the 4-bit transfer completes and returns to idle

#### Reset Behavior (`rst_n == 0`)
`cs_n = 1`, `sclk = 0`, `mosi = 0`, `busy = 0`, `done = 0`.

#### Verification Scenarios
1. Reset state check (`cs_n=1, sclk=0, mosi=0, busy=0, done=0`).
2. Transmit `4'b1010`, `4'b0101`, `4'b1111`, and `4'b0000` back-to-back; sample `mosi` on every rising edge of `sclk` while `cs_n == 0` and verify exact 4-bit MSB-first match.
3. Verify `start` pulses asserted while `busy == 1` are ignored without corrupting the in-flight frame.
4. Verify `done` pulses high for exactly 1 cycle at frame completion and `cs_n` returns high.
