# Design Specification — `pwm4_ctrl`

- **Issue**: #1
- **Designer**: @jun1okamura
- **Shuttle**: `tr1um-mpw-2027test`
- **Target PDK**: `tr1um` (1.0 um CMOS, 2-Metal M1/M2, 5.0 V, 16-pad `OSS_FRAME_GIO` — 14 signal pads + VDD/VSS)
- **Top Module**: `top`
- **Top Cell**: `tr_1um_pwm4_ctrl`
- **Target Clock**: 10.0 MHz (`100.0` ns period)

---

## 1. Overview

`pwm4_ctrl` implements a **4-bit Programmable Pulse-Width Modulation (PWM) Controller** with 4 independent output channels on the OpenSUSI TR-1um 1.0 µm CMOS platform.
It features a shared 4-bit synchronous timebase counter (0 to 15, modulo 16) and four independent 4-bit programmable duty cycle registers (`duty_reg0` .. `duty_reg3`), producing glitch-free registered PWM outputs across all channels.

---

## 2. Functional Specification

### Internal State & Registers
- `cnt[3:0]`: 4-bit free-running timebase counter (counts 0 to 15 when `en == 1`).
- `duty_reg0[3:0]`: 4-bit programmable duty cycle register for Channel 0.
- `duty_reg1[3:0]`: 4-bit programmable duty cycle register for Channel 1.
- `duty_reg2[3:0]`: 4-bit programmable duty cycle register for Channel 2.
- `duty_reg3[3:0]`: 4-bit programmable duty cycle register for Channel 3.
- `pwm_reg[3:0]`: Registered output stage directly driving `pwm[3:0]`.

### Reset & Enable Behavior
- **Asynchronous Active-Low Reset (`rst_n == 0`)**:
  - `cnt <= 4'h0`
  - `duty_reg0 <= 4'h0; duty_reg1 <= 4'h0; duty_reg2 <= 4'h0; duty_reg3 <= 4'h0;`
  - `pwm_reg <= 4'h0`
- **Programming Interface (`wr == 1`)**:
  - When `wr` is asserted on `posedge clk`, `duty[3:0]` is written into the channel selected by `ch[1:0]`:
    - `ch == 2'b00`: `duty_reg0 <= duty`
    - `ch == 2'b01`: `duty_reg1 <= duty`
    - `ch == 2'b10`: `duty_reg2 <= duty`
    - `ch == 2'b11`: `duty_reg3 <= duty`
  - Can be written while disabled (`en == 0`) or dynamically on-the-fly (`en == 1`).
- **PWM Operation (`en == 1`)**:
  - `cnt <= cnt + 1`
  - For each channel $i \in \{0, 1, 2, 3\}$:
    $$\text{pwm}[i] \Leftarrow (\text{cnt} < \text{duty\_reg}_i)$$
  - High duration per 16-cycle frame equals `duty_reg` clock periods:
    - `duty = 4'd0`: 0/16 high cycles (0.0% duty cycle)
    - `duty = 4'd4`: 4/16 high cycles (25.0% duty cycle)
    - `duty = 4'd8`: 8/16 high cycles (50.0% duty cycle)
    - `duty = 4'd12`: 12/16 high cycles (75.0% duty cycle)
    - `duty = 4'd15`: 15/16 high cycles (93.75% duty cycle)
- **Disabled Operation (`en == 0`)**:
  - `cnt <= 4'h0`
  - `pwm_reg <= 4'h0` (all outputs silenced)

---

## 3. Pinout (`OSS_FRAME_GIO` 16-Pin Package)

Defined authoritatively in [`constraints/pin_order.cfg`](../constraints/pin_order.cfg):

| Pad | Edge | Signal | Direction | Description |
| :---: | :---: | :--- | :---: | :--- |
| `P1` | North | `clk` | `IN` | System clock (10.0 MHz, 100 ns period) |
| `P2` | North | `ch[0]` | `IN` | Channel select bit 0 |
| `P3` | West | `duty[3]` | `IN` | Duty cycle data bit 3 (MSB) |
| `P4` | West | `duty[2]` | `IN` | Duty cycle data bit 2 |
| `P5` | West | `duty[1]` | `IN` | Duty cycle data bit 1 |
| `P6` | West | `duty[0]` | `IN` | Duty cycle data bit 0 (LSB) |
| `P7` | South | `rst_n` | `IN` | Asynchronous active-low reset |
| `P8` | South | `VSS` | `POWER` | Ground (`0.0 V`) |
| `P9` | South | `en` | `IN` | Global controller enable (active-high) |
| `P10` | South | `wr` | `IN` | Duty cycle register write strobe (active-high) |
| `P11` | East | `pwm[0]` | `OUT` | Registered PWM output Channel 0 |
| `P12` | East | `pwm[1]` | `OUT` | Registered PWM output Channel 1 |
| `P13` | East | `pwm[2]` | `OUT` | Registered PWM output Channel 2 |
| `P14` | East | `pwm[3]` | `OUT` | Registered PWM output Channel 3 |
| `P15` | North | `ch[1]` | `IN` | Channel select bit 1 |
| `P16` | North | `VDD` | `POWER` | Core power supply (`5.0 V` on TR-1um) |

---

## 4. Physical & PPA Targets (TR-1um PoC)

| Metric | Target |
| :--- | :--- |
| Clock Period / Frequency | `<= 100.0 ns` (`>= 10.0 MHz`) |
| Standard Cell Count | `<= 600` cells |
| Core Logic Utilization | `<= 80.0%` |
| OpenROAD / KLayout DRC | `0` violations |
| KLayout LVS (Strict Ports) | `Match` |
| MDP / IP62 Mask DRC | `0` violations |
