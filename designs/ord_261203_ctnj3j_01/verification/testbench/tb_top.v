`timescale 1ns/1ps

module tb_top;

    reg clk;
    reg din;
    reg ein;

    wire q_0, q_1, q_2, q_3, q_4, q_5, q_6, q_7, q_8, q_9;
    wire out;

    wire [9:0] q_bus = {q_9, q_8, q_7, q_6, q_5, q_4, q_3, q_2, q_1, q_0};

    top dut (
        .clk (clk),
        .din (din),
        .ein (ein),
        .q_0 (q_0),
        .q_1 (q_1),
        .q_2 (q_2),
        .q_3 (q_3),
        .q_4 (q_4),
        .q_5 (q_5),
        .q_6 (q_6),
        .q_7 (q_7),
        .q_8 (q_8),
        .q_9 (q_9),
        .out (out)
    );

    // 10 MHz clock (100 ns period)
    initial clk = 1'b0;
    always #50 clk = ~clk;

    reg [9:0] expected_sr;
    reg [9:0] expected_q1;
    reg [9:0] expected_q2;
    reg       expected_out1;
    reg       expected_out2;
    integer i;
    integer tests_passed;
    reg [15:0] lfsr;

    task check_outputs;
        input [9:0] exp_q;
        input       exp_out;
        input [8*32-1:0] label;
        begin
            if (q_bus !== exp_q) begin
                $display("FAIL [%0s]: q_bus=%b, expected=%b (ein=%b)", label, q_bus, exp_q, ein);
                $fatal(1);
            end
            if (out !== exp_out) begin
                $display("FAIL [%0s]: out=%b, expected=%b (ein=%b)", label, out, exp_out, ein);
                $fatal(1);
            end
            tests_passed = tests_passed + 1;
        end
    endtask

    task shift_bit;
        input bit_val;
        input ein_val;
        begin
            @(negedge clk);
            din = bit_val;
            ein = ein_val;
            @(posedge clk);
            #10;
            expected_q2   = expected_q1;
            expected_out2 = expected_out1;
            expected_q1   = ein_val ? expected_sr : 10'b0;
            expected_out1 = expected_sr[9];
            expected_sr   = {expected_sr[8:0], bit_val};
        end
    endtask

    initial begin
        tests_passed = 0;
        din = 1'b0;
        ein = 1'b0;
        expected_sr   = 10'b0;
        expected_q1   = 10'b0;
        expected_q2   = 10'b0;
        expected_out1 = 1'b0;
        expected_out2 = 1'b0;
        lfsr = 16'hACE1;

        // 1. Two clock edges with ein=0 latch 0 through both output stages (q_reg1 -> q_reg2)
        shift_bit(1'b0, 1'b0);
        shift_bit(1'b0, 1'b0);
        if (q_bus !== 10'b0000000000) begin
            $display("FAIL [two_clk_ein_low]: q_bus=%b, expected=0000000000", q_bus);
            $fatal(1);
        end
        tests_passed = tests_passed + 1;

        // 2. Flush remaining 10 cycles with zeros so sr_q, q_reg1/2, and out_reg1/2 are all 0
        for (i = 0; i < 10; i = i + 1) begin
            shift_bit(1'b0, 1'b0);
        end
        expected_sr   = 10'b0;
        expected_q1   = 10'b0;
        expected_q2   = 10'b0;
        expected_out1 = 1'b0;
        expected_out2 = 1'b0;
        check_outputs(10'b0000000000, 1'b0, "flush_zero_ein0");

        // Clock once with ein=1 and verify outputs remain 0
        shift_bit(1'b0, 1'b1);
        check_outputs(10'b0000000000, 1'b0, "flush_zero_ein1");

        // 3. Walking-1 across all 10 stages (verify 2-cycle output register latency)
        shift_bit(1'b1, 1'b1);
        // Cycle 1: sr_q is 10'b0000000001, q_reg1=0, q_reg2=0
        check_outputs(10'b0000000000, 1'b0, "walk1_latency_1");
        shift_bit(1'b0, 1'b1);
        // Cycle 2: sr_q is 10'b0000000010, q_reg1=10'b0000000001, q_reg2=0
        check_outputs(10'b0000000000, 1'b0, "walk1_latency_2");
        for (i = 0; i < 10; i = i + 1) begin
            shift_bit(1'b0, 1'b1);
            check_outputs(expected_q2, expected_out2, "walk1_shift");
        end
        // Shift one more 0 to clear registered outputs
        shift_bit(1'b0, 1'b1);
        check_outputs(10'b0000000000, 1'b0, "walk1_clear");

        // 4. Shift alternating pattern 10'b1010101010 with ein=0 (verify out is ungated & 2-stage registered)
        for (i = 9; i >= 0; i = i - 1) begin
            shift_bit((i % 2 == 1) ? 1'b1 : 1'b0, 1'b0);
            check_outputs(10'b0000000000, expected_out2, "alt_shift_ein0");
        end

        // 5. Verify outputs do NOT change asynchronously when ein toggles between clock edges
        #5;
        ein = 1'b1;
        #5;
        check_outputs(10'b0000000000, expected_out2, "no_async_ein_hi");

        // Clock 1 with ein=1: latches 10'b1010101010 into q_reg1; q_reg2 still holds 0
        shift_bit(1'b0, 1'b1);
        check_outputs(10'b0000000000, expected_out2, "sync_ein_hi_stage1");

        // Clock 2 with ein=0: q_reg2 latches 10'b1010101010 from q_reg1, out_reg2 latches 1 from out_reg1
        shift_bit(1'b0, 1'b0);
        check_outputs(10'b1010101010, 1'b1, "sync_ein_hi_stage2");

        // Toggle ein without clocking: registered outputs must hold 10'b1010101010
        #5;
        ein = 1'b1;
        #5;
        check_outputs(10'b1010101010, 1'b1, "no_async_ein_toggle");

        // Clock 3 with ein=0: q_reg2 latches 0 from q_reg1
        shift_bit(1'b0, 1'b0);
        check_outputs(10'b0000000000, expected_out2, "sync_ein_low_stage2");

        // 6. All-ones pattern (10 cycles to fill sr_q + 2 cycles to propagate through both output stages)
        for (i = 0; i < 12; i = i + 1) begin
            shift_bit(1'b1, 1'b1);
            check_outputs(expected_q2, expected_out2, "all_ones");
        end
        check_outputs(10'b1111111111, 1'b1, "all_ones_final");

        // 7. Pseudo-random stream with toggling ein
        for (i = 0; i < 64; i = i + 1) begin
            lfsr = {lfsr[14:0], lfsr[15] ^ lfsr[13] ^ lfsr[12] ^ lfsr[10]};
            shift_bit(lfsr[0], lfsr[1]);
            check_outputs(expected_q2, expected_out2, "prbs_stream");
        end

        $display("PASS: c4003 2-stage registered 10-bit SIPO shift register verified (%0d checks passed)", tests_passed);
        $finish;
    end

endmodule
