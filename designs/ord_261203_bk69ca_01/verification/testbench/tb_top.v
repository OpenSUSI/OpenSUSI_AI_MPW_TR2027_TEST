`timescale 1ns/1ps

module tb_top;
    reg        clk;
    reg        rst_n;
    reg        en;
    reg        wr;
    reg  [1:0] ch;
    reg  [3:0] duty;
    wire [3:0] pwm;

    integer errors;
    integer tests;

    // Golden reference model state
    reg [3:0] exp_cnt;
    reg [3:0] exp_duty0;
    reg [3:0] exp_duty1;
    reg [3:0] exp_duty2;
    reg [3:0] exp_duty3;
    reg [3:0] exp_pwm;

    top dut (
        .clk   (clk),
        .rst_n (rst_n),
        .en    (en),
        .wr    (wr),
        .ch    (ch),
        .duty  (duty),
        .pwm   (pwm)
    );

    // 10 MHz clock generation (100 ns period)
    initial clk = 1'b0;
    always #50 clk = ~clk;

    task check_pwm;
        input [255:0] label;
        begin
            tests = tests + 1;
            if (pwm !== exp_pwm) begin
                $display("FAIL [%0s]: got pwm=%b, expected pwm=%b (t=%0t)",
                         label, pwm, exp_pwm, $time);
                errors = errors + 1;
            end
        end
    endtask

    // Synchronous single clock-cycle application and verification
    task step_cycle;
        input        t_en;
        input        t_wr;
        input [1:0]  t_ch;
        input [3:0]  t_duty;
        input [255:0] label;
        begin
            @(negedge clk);
            en   = t_en;
            wr   = t_wr;
            ch   = t_ch;
            duty = t_duty;

            @(posedge clk);
            #10;
            // Reference model synchronous state transition
            if (!t_en) begin
                exp_pwm = 4'b0000;
                exp_cnt = 4'h0;
            end else begin
                exp_pwm[0] = (exp_cnt < exp_duty0);
                exp_pwm[1] = (exp_cnt < exp_duty1);
                exp_pwm[2] = (exp_cnt < exp_duty2);
                exp_pwm[3] = (exp_cnt < exp_duty3);
                exp_cnt    = exp_cnt + 1'b1;
            end

            if (t_wr) begin
                case (t_ch)
                    2'b00:   exp_duty0 = t_duty;
                    2'b01:   exp_duty1 = t_duty;
                    2'b10:   exp_duty2 = t_duty;
                    default: exp_duty3 = t_duty;
                endcase
            end

            check_pwm(label);
        end
    endtask

    integer i;

    initial begin
        errors    = 0;
        tests     = 0;
        rst_n     = 1'b0;
        en        = 1'b0;
        wr        = 1'b0;
        ch        = 2'b00;
        duty      = 4'h0;
        exp_cnt   = 4'h0;
        exp_duty0 = 4'h0;
        exp_duty1 = 4'h0;
        exp_duty2 = 4'h0;
        exp_duty3 = 4'h0;
        exp_pwm   = 4'b0000;

        // 1. Asynchronous startup reset test
        #120;
        check_pwm("startup_async_reset");

        // 2. Release reset at negedge
        @(negedge clk);
        rst_n = 1'b1;

        // 3. Verify idle while en = 0
        for (i = 0; i < 4; i = i + 1) begin
            step_cycle(1'b0, 1'b0, 2'b00, 4'h0, "idle_en0");
        end

        // 4. Program 4 channels with different duty cycles while disabled:
        // Ch0 = 0  (0/16 = 0.0%)
        // Ch1 = 4  (4/16 = 25.0%)
        // Ch2 = 8  (8/16 = 50.0%)
        // Ch3 = 12 (12/16 = 75.0%)
        step_cycle(1'b0, 1'b1, 2'b00, 4'd0,  "prog_ch0");
        step_cycle(1'b0, 1'b1, 2'b01, 4'd4,  "prog_ch1");
        step_cycle(1'b0, 1'b1, 2'b10, 4'd8,  "prog_ch2");
        step_cycle(1'b0, 1'b1, 2'b11, 4'd12, "prog_ch3");
        step_cycle(1'b0, 1'b0, 2'b00, 4'h0,  "idle_after_prog");

        // 5. Run 3 full 16-cycle PWM periods (48 clock cycles) with en = 1
        for (i = 0; i < 48; i = i + 1) begin
            step_cycle(1'b1, 1'b0, 2'b00, 4'h0, "pwm_run1");
        end

        // 6. Dynamic on-the-fly reprogramming while en = 1:
        // Ch0 -> 15 (15/16 = 93.75%)
        // Ch1 -> 1  (1/16 = 6.25%)
        // Ch2 -> 14 (14/16 = 87.5%)
        // Ch3 -> 0  (0/16 = 0.0%)
        step_cycle(1'b1, 1'b1, 2'b00, 4'd15, "dyn_prog_ch0");
        step_cycle(1'b1, 1'b1, 2'b01, 4'd1,  "dyn_prog_ch1");
        step_cycle(1'b1, 1'b1, 2'b10, 4'd14, "dyn_prog_ch2");
        step_cycle(1'b1, 1'b1, 2'b11, 4'd0,  "dyn_prog_ch3");

        // 7. Run 2 more full 16-cycle periods (32 clock cycles) with new duties
        for (i = 0; i < 32; i = i + 1) begin
            step_cycle(1'b1, 1'b0, 2'b00, 4'h0, "pwm_run2");
        end

        // 8. Disable test (en = 0)
        for (i = 0; i < 4; i = i + 1) begin
            step_cycle(1'b0, 1'b0, 2'b00, 4'h0, "disable_silence");
        end

        // 9. Mid-run asynchronous reset check
        @(negedge clk);
        en = 1'b1;
        repeat (3) @(posedge clk);
        #20; // Asynchronous assert mid-cycle
        rst_n   = 1'b0;
        exp_pwm = 4'b0000;
        #10;
        check_pwm("mid_run_async_reset");

        // 10. Re-enable after reset: all duty registers must be 0
        @(negedge clk);
        rst_n     = 1'b1;
        exp_cnt   = 4'h0;
        exp_duty0 = 4'h0;
        exp_duty1 = 4'h0;
        exp_duty2 = 4'h0;
        exp_duty3 = 4'h0;
        for (i = 0; i < 16; i = i + 1) begin
            step_cycle(1'b1, 1'b0, 2'b00, 4'h0, "post_reset_zero_duty");
        end

        if (errors == 0) begin
            $display("PASS: %0d/%0d checks passed.", tests, tests);
            $finish;
        end else begin
            $display("FAIL: %0d errors out of %0d checks.", errors, tests);
            $fatal(1);
        end
    end

endmodule
