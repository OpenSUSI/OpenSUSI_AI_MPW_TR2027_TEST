`timescale 1ns/1ps

module tb_top;

    reg        clk;
    reg        rst_n;
    reg        start;
    reg  [3:0] tx_data;
    wire       sclk;
    wire       mosi;
    wire       cs_n;
    wire       busy;
    wire       done;

    top dut (
        .clk     (clk),
        .rst_n   (rst_n),
        .start   (start),
        .tx_data (tx_data),
        .sclk    (sclk),
        .mosi    (mosi),
        .cs_n    (cs_n),
        .busy    (busy),
        .done    (done)
    );

    // 10 MHz system clock (100 ns period)
    initial clk = 1'b0;
    always #50 clk = ~clk;

    // SPI Mode 0 slave sampler: capture mosi on every rising edge of sclk while cs_n == 0
    reg [3:0] rx_shift;
    integer   rx_bits;
    reg       capture_en;

    always @(posedge sclk) begin
        if (capture_en && (rst_n === 1'b1)) begin
            if (cs_n !== 1'b0) begin
                $display("FAIL: sclk rising edge observed while cs_n=%b", cs_n);
                $fatal(1);
            end
            rx_shift <= {rx_shift[2:0], mosi};
            rx_bits  <= rx_bits + 1;
        end
    end

    task check_idle_state;
        input [8*32-1:0] label;
        begin
            if (cs_n !== 1'b1 || sclk !== 1'b0 || mosi !== 1'b0 || busy !== 1'b0 || done !== 1'b0) begin
                $display("FAIL [%0s]: expected idle (cs_n=1 sclk=0 mosi=0 busy=0 done=0), got cs_n=%b sclk=%b mosi=%b busy=%b done=%b",
                         label, cs_n, sclk, mosi, busy, done);
                $fatal(1);
            end
        end
    endtask

    task send_and_verify;
        input [3:0] word;
        input       inject_busy_start;
        input [3:0] decoy_word;
        integer     cycle;
        integer     done_count;
        begin
            rx_shift   = 4'b0000;
            rx_bits    = 0;
            done_count = 0;

            // Present start pulse before posedge clk
            @(negedge clk);
            tx_data = word;
            start   = 1'b1;

            // Cycle 0: start is sampled
            @(posedge clk);
            #10;
            if (busy !== 1'b1 || cs_n !== 1'b0 || sclk !== 1'b0 || done !== 1'b0 || mosi !== word[3]) begin
                $display("FAIL [start word=%b]: busy=%b cs_n=%b sclk=%b done=%b mosi=%b (exp mosi=%b)",
                         word, busy, cs_n, sclk, done, mosi, word[3]);
                $fatal(1);
            end

            @(negedge clk);
            start   = 1'b0;
            tx_data = 4'b0000;

            // Remaining 8 cycles of the 4-bit frame (T1..T8)
            for (cycle = 1; cycle <= 8; cycle = cycle + 1) begin
                if (inject_busy_start && (cycle == 3 || cycle == 5)) begin
                    @(negedge clk);
                    tx_data = decoy_word;
                    start   = 1'b1;
                end else if (inject_busy_start && (cycle == 4 || cycle == 6)) begin
                    @(negedge clk);
                    tx_data = 4'b0000;
                    start   = 1'b0;
                end

                @(posedge clk);
                #10;

                if (cycle < 8) begin
                    if (busy !== 1'b1 || cs_n !== 1'b0 || done !== 1'b0) begin
                        $display("FAIL [mid-frame word=%b cycle=%0d]: busy=%b cs_n=%b done=%b",
                                 word, cycle, busy, cs_n, done);
                        $fatal(1);
                    end
                end else begin
                    // Cycle 8: frame completes, done pulses high, cs_n returns high, busy returns low
                    if (done !== 1'b1 || busy !== 1'b0 || cs_n !== 1'b1 || sclk !== 1'b0 || mosi !== 1'b0) begin
                        $display("FAIL [complete word=%b]: done=%b busy=%b cs_n=%b sclk=%b mosi=%b",
                                 word, done, busy, cs_n, sclk, mosi);
                        $fatal(1);
                    end
                    done_count = done_count + 1;
                end
            end

            // Verify captured 4-bit MSB-first data
            if (rx_bits !== 4) begin
                $display("FAIL [word=%b]: expected 4 sclk rising edges, got %0d", word, rx_bits);
                $fatal(1);
            end
            if (rx_shift !== word) begin
                $display("FAIL [word=%b]: captured %b, expected %b", word, rx_shift, word);
                $fatal(1);
            end

            // Verify done is a single-cycle pulse (clears on the next clock edge)
            @(posedge clk);
            #10;
            if (done !== 1'b0 || done_count !== 1) begin
                $display("FAIL [done pulse word=%b]: done=%b done_count=%0d", word, done, done_count);
                $fatal(1);
            end
            check_idle_state("post_frame");
        end
    endtask

    // Back-to-back transfer helper (starts next frame immediately on the done cycle when busy==0)
    task send_back_to_back;
        input [3:0] w0;
        input [3:0] w1;
        integer     cycle;
        begin
            // First frame: start -> cycles 1..8
            rx_shift = 4'b0000;
            rx_bits  = 0;

            @(negedge clk);
            tx_data = w0;
            start   = 1'b1;

            @(posedge clk);
            #10;
            if (busy !== 1'b1 || cs_n !== 1'b0) begin
                $display("FAIL [b2b w0 start]: busy=%b cs_n=%b", busy, cs_n);
                $fatal(1);
            end

            @(negedge clk);
            start   = 1'b0;
            tx_data = 4'b0000;

            for (cycle = 1; cycle <= 8; cycle = cycle + 1) begin
                @(posedge clk);
                #10;
            end

            if (done !== 1'b1 || busy !== 1'b0 || cs_n !== 1'b1 || rx_bits !== 4 || rx_shift !== w0) begin
                $display("FAIL [b2b w0 end]: done=%b busy=%b cs_n=%b rx_bits=%0d rx_shift=%b exp=%b",
                         done, busy, cs_n, rx_bits, rx_shift, w0);
                $fatal(1);
            end

            // Immediately assert start for w1 while done==1 and busy==0
            rx_shift = 4'b0000;
            rx_bits  = 0;
            @(negedge clk);
            tx_data = w1;
            start   = 1'b1;

            @(posedge clk);
            #10;
            if (done !== 1'b0 || busy !== 1'b1 || cs_n !== 1'b0 || mosi !== w1[3]) begin
                $display("FAIL [b2b w1 start]: done=%b busy=%b cs_n=%b mosi=%b exp=%b",
                         done, busy, cs_n, mosi, w1[3]);
                $fatal(1);
            end

            @(negedge clk);
            start   = 1'b0;
            tx_data = 4'b0000;

            for (cycle = 1; cycle <= 8; cycle = cycle + 1) begin
                @(posedge clk);
                #10;
            end

            if (done !== 1'b1 || busy !== 1'b0 || cs_n !== 1'b1 || rx_bits !== 4 || rx_shift !== w1) begin
                $display("FAIL [b2b w1 end]: done=%b busy=%b cs_n=%b rx_bits=%0d rx_shift=%b exp=%b",
                         done, busy, cs_n, rx_bits, rx_shift, w1);
                $fatal(1);
            end

            @(posedge clk);
            #10;
            check_idle_state("b2b_end");
        end
    endtask

    initial begin
        rst_n      = 1'b0;
        start      = 1'b0;
        tx_data    = 4'b0000;
        capture_en = 1'b0;
        rx_shift   = 4'b0000;
        rx_bits    = 0;

        // Scenario 1: Reset state check
        #120;
        check_idle_state("async_reset");

        @(negedge clk);
        rst_n      = 1'b1;
        capture_en = 1'b1;

        @(posedge clk);
        #10;
        check_idle_state("post_reset");

        // Scenario 2 & 4: Transmit 1010, 0101, 1111, 0000 back-to-back and check done/cs_n
        send_back_to_back(4'b1010, 4'b0101);
        send_back_to_back(4'b1111, 4'b0000);

        // Scenario 3: Verify start pulses while busy == 1 are ignored
        send_and_verify(4'b1100, 1'b1, 4'b0011);
        send_and_verify(4'b0110, 1'b1, 4'b1001);

        // Mid-run async reset check
        @(negedge clk);
        tx_data = 4'b1011;
        start   = 1'b1;
        @(posedge clk);
        #10;
        @(negedge clk);
        start = 1'b0;
        @(posedge clk);
        #10;
        if (busy !== 1'b1 || cs_n !== 1'b0) begin
            $display("FAIL [pre_mid_reset]: expected active transfer");
            $fatal(1);
        end

        // Assert async reset mid-transfer
        capture_en = 1'b0;
        #20;
        rst_n = 1'b0;
        #20;
        check_idle_state("mid_run_reset");

        @(negedge clk);
        rst_n      = 1'b1;
        capture_en = 1'b1;
        @(posedge clk);
        #10;
        check_idle_state("post_mid_reset");

        // Final sanity transfer after mid-run reset
        send_and_verify(4'b1001, 1'b0, 4'b0000);

        $display("PASS: spi_tx4 all verification scenarios passed (reset, back-to-back 1010/0101/1111/0000, busy-start ignore, single-cycle done, mid-run reset)");
        $finish;
    end

endmodule
