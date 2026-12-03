# Design Specification — `cnt7seg`

- **Issue**: #11
- **Designer**: @jun1okamura
- **Shuttle**: `tr1um-mpw-2027test`
- **Target PDK**: `tr1um` (1.0 um CMOS, 2-Metal M1/M2, 5.0 V, 16-pad `OSS_FRAME_GIO` — 14 signal pads + VDD/VSS)
- **Top Module**: `top`
- **Top Cell**: `tr_1um_cnt7seg`
- **Target Clock**: 10.0 MHz (`100.0` ns period)

---

## Functional & Pinout Specification

#### Overview
A compact, breadboard-ready **4-bit Synchronous Up/Down Hexadecimal Counter with 7-Segment LED Decoder** targeting the TR-1um 1.0 um 2-metal CMOS process (`OSS_FRAME_GIO` 16-pad frame).
Designed as the 4th chip on the `OpenSUSI_AI_MPW_TR2027_TEST` 8×8 shuttle and the first zero-shot chip synthesized end-to-end by **Keyless Antigravity CLI (`agy` + GCP WIF `AGY_ADC_AUTH=true`)**.

#### Ports (14 scalar signal pins + VDD/VSS)
- `clk` (IN, 1 bit): System clock (10 MHz target, 100 ns period, rising-edge triggered)
- `rst_n` (IN, 1 bit): Asynchronous active-low reset (`count <= 4'h0`)
- `en` (IN, 1 bit): Synchronous count enable (`1` = step counter, `0` = hold)
- `up_dn` (IN, 1 bit): Count direction (`1` = increment `0 -> F -> 0`, `0` = decrement `F -> 0 -> F`)
- `clr` (IN, 1 bit): Synchronous clear (`1` = load `4'h0` on next `posedge clk`; has priority over `en`)
- `seg[6:0]` (OUT, 7 bits): Active-high 7-segment display outputs `{g, f, e, d, c, b, a}` (`seg[0]=a` .. `seg[6]=g`) displaying hexadecimal `0`–`F`
- `tc` (OUT, 1 bit): Terminal count cascade flag (`1` when `en && !clr && ((up_dn && count == 4'hF) || (!up_dn && count == 4'h0))`, else `0`)
- `zero` (OUT, 1 bit): High (`1`) when `count == 4'h0`, else `0`

#### Functional Behavior
1. **Asynchronous Reset (`rst_n == 0`)**: Sets internal 4-bit counter `count <= 4'h0`.
2. **Synchronous Clear (`clr == 1`)**: On `posedge clk`, sets `count <= 4'h0` regardless of `en` or `up_dn`.
3. **Count Up (`clr == 0`, `en == 1`, `up_dn == 1`)**: On `posedge clk`, `count <= count + 4'd1` (wraps `4'hF -> 4'h0`).
4. **Count Down (`clr == 0`, `en == 1`, `up_dn == 0`)**: On `posedge clk`, `count <= count - 4'd1` (wraps `4'h0 -> 4'hF`).
5. **Hold (`clr == 0`, `en == 0`)**: `count` retains its value.
6. **7-Segment Hexadecimal Decoding (`seg[6:0] = {g, f, e, d, c, b, a}`, active-high)**:
   - `4'h0`: `7'b011_1111` (`0`)
   - `4'h1`: `7'b000_0110` (`1`)
   - `4'h2`: `7'b101_1011` (`2`)
   - `4'h3`: `7'b100_1111` (`3`)
   - `4'h4`: `7'b110_0110` (`4`)
   - `4'h5`: `7'b110_1101` (`5`)
   - `4'h6`: `7'b111_1101` (`6`)
   - `4'h7`: `7'b000_0111` (`7`)
   - `4'h8`: `7'b111_1111` (`8`)
   - `4'h9`: `7'b110_1111` (`9`)
   - `4'hA`: `7'b111_0111` (`A`)
   - `4'hB`: `7'b111_1100` (`b`)
   - `4'hC`: `7'b011_1001` (`C`)
   - `4'hD`: `7'b101_1110` (`d`)
   - `4'hE`: `7'b111_1001` (`E`)
   - `4'hF`: `7'b111_0001` (`F`)

#### Verification Scenarios
1. Asynchronous active-low reset verifies `count == 0`, `seg == 7'b011_1111`, `zero == 1`, `tc == 0` when `en == 0`.
2. Full count-up sweep `0 -> F -> 0` checking every 7-segment pattern (`0`–`F`), `zero`, and `tc` at `4'hF`.
3. Hold behavior (`en == 0`) retains state and forces `tc == 0`.
4. Full count-down sweep `0 -> F -> 0` checking wrap-around `0 -> F`, `tc` at `4'h0`, and all 7-segment patterns.
5. Synchronous clear (`clr == 1`) overrides `en == 1` and resets to `0` on the next clock edge while forcing `tc == 0`.
6. Both RTL simulation (`iverilog`) and Gate-Level simulation (`-DGATE_LEVEL`) must pass with zero mismatches.

---

## References

- OpenSUSI TR-1um PDK (`OSS_FRAME_GIO` 16-pad frame, `tr1um_os_sc_11t__*` standard cell library)
