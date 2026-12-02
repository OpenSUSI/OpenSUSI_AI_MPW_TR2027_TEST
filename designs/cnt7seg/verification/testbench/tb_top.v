`timescale 1ns/1ps

// =============================================================================
// Self-Checking Testbench for cnt7seg (RTL & Gate-Level compatible)
// =============================================================================
module tb_top;

    reg        clk;
    reg        rst_n;
    reg        en;
    reg        up_dn;
    reg        clr;
    wire [6:0] seg;
    wire       tc;
    wire       zero;

    // Instantiate DUT strictly via top-level ports
    top dut (
        .clk   (clk),
        .rst_n (rst_n),
        .en    (en),
        .up_dn (up_dn),
        .clr   (clr),
        .seg   (seg),
        .tc    (tc),
        .zero  (zero)
    );

    // 10 MHz clock (100 ns period)
    initial clk = 1'b0;
    always #50 clk = ~clk;

    // Golden 7-segment lookup function
    function [6:0] exp_seg;
        input [3:0] val;
        begin
            case (val)
                4'h0:    exp_seg = 7'b011_1111;
                4'h1:    exp_seg = 7'b000_0110;
                4'h2:    exp_seg = 7'b101_1011;
                4'h3:    exp_seg = 7'b100_1111;
                4'h4:    exp_seg = 7'b110_0110;
                4'h5:    exp_seg = 7'b110_1101;
                4'h6:    exp_seg = 7'b111_1101;
                4'h7:    exp_seg = 7'b000_0111;
                4'h8:    exp_seg = 7'b111_1111;
                4'h9:    exp_seg = 7'b110_1111;
                4'hA:    exp_seg = 7'b111_0111;
                4'hB:    exp_seg = 7'b111_1100;
                4'hC:    exp_seg = 7'b011_1001;
                4'hD:    exp_seg = 7'b101_1110;
                4'hE:    exp_seg = 7'b111_1001;
                4'hF:    exp_seg = 7'b111_0001;
                default: exp_seg = 7'b011_1111;
            endcase
        end
    endfunction

    integer errors;
    integer i;
    reg [3:0] expected_cnt;

    task check_outputs;
        input [3:0] exp_c;
        input       cur_en;
        input       cur_up_dn;
        input       cur_clr;
        input [8*24-1:0] label;
        reg [6:0] e_seg;
        reg       e_zero;
        reg       e_tc;
        begin
            e_seg  = exp_seg(exp_c);
            e_zero = (exp_c == 4'h0);
            e_tc   = cur_en && !cur_clr && ((cur_up_dn && (exp_c == 4'hF)) || (!cur_up_dn && (exp_c == 4'h0)));

            if (seg !== e_seg || zero !== e_zero || tc !== e_tc) begin
                $display("FAIL [%0s]: exp_cnt=%0h en=%b up_dn=%b clr=%b | got seg=%b zero=%b tc=%b | exp seg=%b zero=%b tc=%b",
                         label, exp_c, cur_en, cur_up_dn, cur_clr, seg, zero, tc, e_seg, e_zero, e_tc);
                errors = errors + 1;
                $fatal(1);
            end
        end
    endtask

    initial begin
        errors = 0;
        rst_n  = 1'b0;
        en     = 1'b0;
        up_dn  = 1'b1;
        clr    = 1'b0;

        // ---------------------------------------------------------------------
        // 1. Asynchronous active-low reset check at startup
        // ---------------------------------------------------------------------
        #20;
        check_outputs(4'h0, 1'b0, 1'b1, 1'b0, "ASYNC_RST_STARTUP");

        // Release reset on negedge clk
        @(negedge clk);
        rst_n = 1'b1;
        #10;
        check_outputs(4'h0, 1'b0, 1'b1, 1'b0, "POST_RST_HOLD");

        // ---------------------------------------------------------------------
        // 2. Full count-up sweep: 0 -> F -> 0
        // ---------------------------------------------------------------------
        @(negedge clk);
        en    = 1'b1;
        up_dn = 1'b1;
        clr   = 1'b0;
        #10;
        check_outputs(4'h0, 1'b1, 1'b1, 1'b0, "UP_START_0");

        expected_cnt = 4'h0;
        for (i = 0; i < 16; i = i + 1) begin
            @(posedge clk);
            #10;
            expected_cnt = expected_cnt + 4'd1;
            check_outputs(expected_cnt, 1'b1, 1'b1, 1'b0, "COUNT_UP_SWEEP");
        end

        // Confirm wrapped back to 0
        if (expected_cnt !== 4'h0) begin
            $display("FAIL: internal testbench wrap check");
            $fatal(1);
        end

        // ---------------------------------------------------------------------
        // 3. Hold behavior (en == 0) retains state and forces tc == 0
        // ---------------------------------------------------------------------
        // Advance to 4'hF first so we also prove tc drops to 0 when en=0
        for (i = 0; i < 15; i = i + 1) begin
            @(posedge clk);
            #10;
            expected_cnt = expected_cnt + 4'd1;
        end
        check_outputs(4'hF, 1'b1, 1'b1, 1'b0, "AT_F_TC_HIGH");

        @(negedge clk);
        en = 1'b0;
        #10;
        check_outputs(4'hF, 1'b0, 1'b1, 1'b0, "HOLD_AT_F_TC_LOW");

        // Clock 3 cycles while held
        for (i = 0; i < 3; i = i + 1) begin
            @(posedge clk);
            #10;
            check_outputs(4'hF, 1'b0, 1'b1, 1'b0, "HOLD_RETAIN_F");
        end

        // ---------------------------------------------------------------------
        // 4. Synchronous clear (clr == 1) overrides en == 1 and forces tc == 0
        // ---------------------------------------------------------------------
        @(negedge clk);
        en    = 1'b1;
        up_dn = 1'b1;
        clr   = 1'b1;
        #10;
        // Before posedge clk, count is still 4'hF, but clr=1 forces tc=0
        check_outputs(4'hF, 1'b1, 1'b1, 1'b1, "CLR_PRE_EDGE_TC_LOW");

        @(posedge clk);
        #10;
        // After posedge clk, count is 4'h0, clr still 1 -> tc=0, zero=1
        check_outputs(4'h0, 1'b1, 1'b1, 1'b1, "CLR_POST_EDGE_ZERO");

        // ---------------------------------------------------------------------
        // 5. Full count-down sweep: 0 -> F -> 0
        // ---------------------------------------------------------------------
        @(negedge clk);
        clr   = 1'b0;
        en    = 1'b1;
        up_dn = 1'b0;
        #10;
        // At count == 0, en == 1, up_dn == 0, clr == 0 -> tc MUST be 1
        check_outputs(4'h0, 1'b1, 1'b0, 1'b0, "DOWN_AT_0_TC_HIGH");

        expected_cnt = 4'h0;
        for (i = 0; i < 16; i = i + 1) begin
            @(posedge clk);
            #10;
            expected_cnt = expected_cnt - 4'd1;
            check_outputs(expected_cnt, 1'b1, 1'b0, 1'b0, "COUNT_DOWN_SWEEP");
        end

        // ---------------------------------------------------------------------
        // 6. Mid-run asynchronous reset check
        // ---------------------------------------------------------------------
        // Step down 3 times to reach 4'hD
        for (i = 0; i < 3; i = i + 1) begin
            @(posedge clk);
            #10;
            expected_cnt = expected_cnt - 4'd1;
        end
        check_outputs(4'hD, 1'b1, 1'b0, 1'b0, "PRE_MIDRUN_RST");

        // Assert async reset away from clock edge
        #15;
        rst_n = 1'b0;
        en    = 1'b0;
        #10;
        check_outputs(4'h0, 1'b0, 1'b0, 1'b0, "MIDRUN_ASYNC_RST");

        @(negedge clk);
        rst_n = 1'b1;
        #10;
        check_outputs(4'h0, 1'b0, 1'b0, 1'b0, "POST_MIDRUN_RST");

        $display("PASS: cnt7seg verification complete (0 errors).");
        $finish;
    end

endmodule
