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
        begin
            @(negedge clk);
            din = bit_val;
            @(posedge clk);
            #10;
            expected_sr = {expected_sr[8:0], bit_val};
        end
    endtask

    initial begin
        tests_passed = 0;
        din = 1'b0;
        ein = 1'b0;
        expected_sr = 10'b0;
        lfsr = 16'hACE1;

        // 1. Verify ein=0 forces all parallel outputs to 0 even before shift register is flushed
        #20;
        if (q_bus !== 10'b0000000000) begin
            $display("FAIL [startup_ein_low]: q_bus=%b, expected=0000000000", q_bus);
            $fatal(1);
        end
        tests_passed = tests_passed + 1;

        // 2. Flush all 10 stages with zeros while ein=0
        for (i = 0; i < 10; i = i + 1) begin
            shift_bit(1'b0);
        end
        check_outputs(10'b0000000000, 1'b0, "flush_zero_ein0");

        // Enable parallel outputs and verify all zeros
        ein = 1'b1;
        #10;
        check_outputs(10'b0000000000, 1'b0, "flush_zero_ein1");

        // 3. Walking-1 across all 10 stages (q_0 -> q_9 and out)
        shift_bit(1'b1);
        check_outputs(10'b0000000001, 1'b0, "walk1_stage0");
        for (i = 1; i < 10; i = i + 1) begin
            shift_bit(1'b0);
            check_outputs(expected_sr, expected_sr[9], "walk1_shift");
        end
        // Shift one more 0 to clear stage 9
        shift_bit(1'b0);
        check_outputs(10'b0000000000, 1'b0, "walk1_clear");

        // 4. Shift alternating pattern 10'b1010101010 with ein=0 (verify out is ungated)
        ein = 1'b0;
        for (i = 9; i >= 0; i = i - 1) begin
            shift_bit((i % 2 == 1) ? 1'b1 : 1'b0);
            check_outputs(10'b0000000000, expected_sr[9], "alt_shift_ein0");
        end
        // Assert ein=1 without clocking and verify pattern appears on q_0..q_9
        #5;
        ein = 1'b1;
        #5;
        check_outputs(10'b1010101010, 1'b1, "alt_enable_hi");

        // 5. Asynchronous ein gating test (no clock edge)
        ein = 1'b0;
        #5;
        check_outputs(10'b0000000000, 1'b1, "async_ein_low");
        ein = 1'b1;
        #5;
        check_outputs(10'b1010101010, 1'b1, "async_ein_hi");

        // 6. All-ones pattern
        for (i = 0; i < 10; i = i + 1) begin
            shift_bit(1'b1);
            check_outputs(expected_sr, expected_sr[9], "all_ones");
        end
        check_outputs(10'b1111111111, 1'b1, "all_ones_final");

        // 7. Pseudo-random stream with toggling ein
        for (i = 0; i < 50; i = i + 1) begin
            lfsr = {lfsr[14:0], lfsr[15] ^ lfsr[13] ^ lfsr[12] ^ lfsr[10]};
            ein = lfsr[1];
            shift_bit(lfsr[0]);
            check_outputs(ein ? expected_sr : 10'b0, expected_sr[9], "prbs_stream");
        end

        $display("PASS: c4003 10-bit SIPO shift register verified (%0d checks passed)", tests_passed);
        $finish;
    end

endmodule
