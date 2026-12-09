`timescale 1ns/1ps

module tb_top;

    localparam integer CLK_HALF = 100;  // 200 ns period = 5.0 MHz
    localparam integer BAUD_DIV = 1042; // 5 MHz / 4800 bps

    reg  clk;
    reg  rst_n;
    reg  en;
    wire uart_tx;
    reg  uart_rx;
    reg  tx_data;
    reg  tx_ready;
    wire tx_busy;
    wire rx_data;
    wire rx_done;
    wire rx_error;

    reg        loopback_en;
    reg        ext_rx_drive;
    wire       uart_rx_mux;

    assign uart_rx_mux = loopback_en ? uart_tx : ext_rx_drive;

    always @(*) begin
        uart_rx = uart_rx_mux;
    end

    UART_LITE dut (
        .clk      (clk),
        .rst_n    (rst_n),
        .en       (en),
        .uart_tx  (uart_tx),
        .uart_rx  (uart_rx),
        .tx_data  (tx_data),
        .tx_ready (tx_ready),
        .tx_busy  (tx_busy),
        .rx_data  (rx_data),
        .rx_done  (rx_done),
        .rx_error (rx_error)
    );

    initial clk = 1'b0;
    always #CLK_HALF clk = ~clk;

    // -------------------------------------------------------------------------
    // Helper tasks
    // -------------------------------------------------------------------------
    task apply_reset;
        begin
            rst_n        = 1'b0;
            en           = 1'b0;
            tx_data      = 1'b0;
            tx_ready     = 1'b0;
            ext_rx_drive = 1'b1;
            repeat (4) @(posedge clk);
            #10;
            if (uart_tx !== 1'b1 || tx_busy !== 1'b0 || rx_done !== 1'b0 ||
                rx_data !== 1'b0 || rx_error !== 1'b0) begin
                $display("FAIL: Reset state mismatch: uart_tx=%b tx_busy=%b rx_done=%b rx_data=%b rx_error=%b",
                         uart_tx, tx_busy, rx_done, rx_data, rx_error);
                $fatal(1);
            end
            @(negedge clk);
            rst_n = 1'b1;
            en    = 1'b1;
            repeat (2) @(posedge clk);
        end
    endtask

    // Load 8 bits LSB-first into TX via tx_data/tx_ready handshake
    task send_host_tx_byte;
        input [7:0] data_byte;
        integer i;
        begin
            // Wait until not busy
            while (tx_busy === 1'b1) begin
                @(posedge clk);
                #10;
            end
            for (i = 0; i < 8; i = i + 1) begin
                @(negedge clk);
                tx_data  = data_byte[i];
                tx_ready = 1'b1;
                @(posedge clk);
            end
            @(negedge clk);
            tx_ready = 1'b0;
            tx_data  = 1'b0;
            #10;
            if (tx_busy !== 1'b1) begin
                $display("FAIL: tx_busy did not assert after loading byte 0x%02h", data_byte);
                $fatal(1);
            end
        end
    endtask

    // Capture 8 bits LSB-first from RX when rx_done asserts
    task capture_host_rx_byte;
        output [7:0] captured;
        integer i;
        integer timeout;
        begin
            captured = 8'h00;
            timeout  = 0;
            while (rx_done !== 1'b1) begin
                @(posedge clk);
                #10;
                timeout = timeout + 1;
                if (timeout > (BAUD_DIV * 14)) begin
                    $display("FAIL: Timeout waiting for rx_done");
                    $fatal(1);
                end
            end
            for (i = 0; i < 8; i = i + 1) begin
                if (rx_done !== 1'b1) begin
                    $display("FAIL: rx_done deasserted early at bit %0d", i);
                    $fatal(1);
                end
                captured[i] = rx_data;
                @(posedge clk);
                #10;
            end
            if (rx_done !== 1'b0) begin
                $display("FAIL: rx_done remained high after 8 bits");
                $fatal(1);
            end
        end
    endtask

    // Drive an external UART 8N1 frame (with configurable stop bit for error testing)
    task drive_uart_rx_frame;
        input [7:0] data_byte;
        input       stop_bit;
        integer i;
        begin
            // Start bit (0)
            @(negedge clk);
            ext_rx_drive = 1'b0;
            repeat (BAUD_DIV) @(posedge clk);

            // 8 Data bits (LSB first)
            for (i = 0; i < 8; i = i + 1) begin
                @(negedge clk);
                ext_rx_drive = data_byte[i];
                repeat (BAUD_DIV) @(posedge clk);
            end

            // Stop bit
            @(negedge clk);
            ext_rx_drive = stop_bit;
            repeat (BAUD_DIV) @(posedge clk);

            // Return to idle high
            @(negedge clk);
            ext_rx_drive = 1'b1;
            repeat (20) @(posedge clk);
        end
    endtask

    reg [7:0] rx_byte;

    initial begin
        loopback_en  = 1'b1;
        ext_rx_drive = 1'b1;
        tx_data      = 1'b0;
        tx_ready     = 1'b0;
        en           = 1'b0;
        rst_n        = 1'b0;

        // ---------------------------------------------------------------------
        // Test 1: Startup Asynchronous Reset
        // ---------------------------------------------------------------------
        apply_reset();

        // ---------------------------------------------------------------------
        // Test 2: TX -> RX Loopback (0xA5 and 0x3C)
        // ---------------------------------------------------------------------
        loopback_en = 1'b1;

        send_host_tx_byte(8'hA5);
        capture_host_rx_byte(rx_byte);
        if (rx_byte !== 8'hA5 || rx_error !== 1'b0) begin
            $display("FAIL: Loopback byte 1 mismatch: got 0x%02h (expected 0xA5), rx_error=%b", rx_byte, rx_error);
            $fatal(1);
        end
        // Wait for TX to finish stop bit
        while (tx_busy === 1'b1) begin
            @(posedge clk);
            #10;
        end

        send_host_tx_byte(8'h3C);
        capture_host_rx_byte(rx_byte);
        if (rx_byte !== 8'h3C || rx_error !== 1'b0) begin
            $display("FAIL: Loopback byte 2 mismatch: got 0x%02h (expected 0x3C), rx_error=%b", rx_byte, rx_error);
            $fatal(1);
        end
        while (tx_busy === 1'b1) begin
            @(posedge clk);
            #10;
        end

        // ---------------------------------------------------------------------
        // Test 3: Framing Error Detection (stop bit = 0) & Recovery
        // ---------------------------------------------------------------------
        loopback_en = 1'b0;
        repeat (10) @(posedge clk);

        drive_uart_rx_frame(8'h55, 1'b0);
        #10;
        if (rx_error !== 1'b1) begin
            $display("FAIL: Expected rx_error=1 on framing error, got %b", rx_error);
            $fatal(1);
        end

        // Recovery with a valid frame 0x5A (stop bit = 1)
        fork
            drive_uart_rx_frame(8'h5A, 1'b1);
            capture_host_rx_byte(rx_byte);
        join
        if (rx_byte !== 8'h5A || rx_error !== 1'b0) begin
            $display("FAIL: Recovery frame mismatch: got 0x%02h (expected 0x5A), rx_error=%b", rx_byte, rx_error);
            $fatal(1);
        end

        // ---------------------------------------------------------------------
        // Test 4: Mid-Run Asynchronous Reset
        // ---------------------------------------------------------------------
        loopback_en = 1'b1;
        send_host_tx_byte(8'hFF);
        repeat (50) @(posedge clk);
        apply_reset();

        $display("PASS: UART_LITE passed reset, 4800 bps 8N1 loopback, framing error, recovery, and mid-run reset tests.");
        $finish;
    end

endmodule
