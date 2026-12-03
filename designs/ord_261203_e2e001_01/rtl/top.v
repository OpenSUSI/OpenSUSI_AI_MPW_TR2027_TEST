// =============================================================================
// OpenSUSI x Google AI-Assisted Chip Design Platform
// Project: pwm4_ctrl (4-bit Programmable PWM Controller)
// PDK    : OpenSUSI TR-1um 1.0 um CMOS (5.0V, 2-Metal M1/M2)
// Top    : top (Cell: tr_1um_pwm4_ctrl)
// =============================================================================

module top (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       en,
    input  wire       wr,
    input  wire [1:0] ch,
    input  wire [3:0] duty,
    output wire [3:0] pwm
);

    reg [3:0] cnt;
    reg [3:0] duty_reg0;
    reg [3:0] duty_reg1;
    reg [3:0] duty_reg2;
    reg [3:0] duty_reg3;
    reg [3:0] pwm_reg;

    assign pwm = pwm_reg;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            cnt       <= 4'b0000;
            duty_reg0 <= 4'b0000;
            duty_reg1 <= 4'b0000;
            duty_reg2 <= 4'b0000;
            duty_reg3 <= 4'b0000;
            pwm_reg   <= 4'b0000;
        end else begin
            // Programmable channel duty cycle write
            if (wr) begin
                case (ch)
                    2'b00:   duty_reg0 <= duty;
                    2'b01:   duty_reg1 <= duty;
                    2'b10:   duty_reg2 <= duty;
                    default: duty_reg3 <= duty;
                endcase
            end

            // 4-bit Counter & Glitch-Free Registered PWM Generation
            if (en) begin
                cnt        <= cnt + 1'b1;
                pwm_reg[0] <= (cnt < duty_reg0);
                pwm_reg[1] <= (cnt < duty_reg1);
                pwm_reg[2] <= (cnt < duty_reg2);
                pwm_reg[3] <= (cnt < duty_reg3);
            end else begin
                cnt     <= 4'b0000;
                pwm_reg <= 4'b0000;
            end
        end
    end

endmodule
