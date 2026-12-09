// =============================================================================
// Module: UART_LITE
// Description: Simple 8N1 4800 bps UART (5.0 MHz clock) with 1-bit serial
//              handshake interface for OpenSUSI TR-1um 16-pad OSS_FRAME_GIO.
// =============================================================================
`timescale 1ns/1ps

module UART_LITE (
    input  wire clk,
    input  wire rst_n,
    input  wire en,
    output reg  uart_tx,
    input  wire uart_rx,
    input  wire tx_data,
    input  wire tx_ready,
    output reg  tx_busy,
    output reg  rx_data,
    output reg  rx_done,
    output reg  rx_error
);

    // 5.0 MHz / 4800 bps = 1041.67 -> 1042 cycles per bit
    localparam [10:0] BAUD_LAST = 11'd1041;
    localparam [10:0] BAUD_HALF = 11'd520;

    // TX FSM states
    localparam [1:0] TX_IDLE  = 2'd0;
    localparam [1:0] TX_START = 2'd1;
    localparam [1:0] TX_DATA  = 2'd2;
    localparam [1:0] TX_STOP  = 2'd3;

    // RX FSM states
    localparam [2:0] RX_IDLE  = 3'd0;
    localparam [2:0] RX_START = 3'd1;
    localparam [2:0] RX_DATA  = 3'd2;
    localparam [2:0] RX_STOP  = 3'd3;
    localparam [2:0] RX_OUT   = 3'd4;

    // TX registers
    reg [1:0]  tx_state;
    reg [7:0]  tx_shift;
    reg [2:0]  tx_load_cnt;
    reg [2:0]  tx_bit_cnt;
    reg [10:0] tx_baud_cnt;

    // RX synchronizer and registers
    reg        rx_sync1;
    reg        rx_sync2;
    reg        rx_prev;
    reg [2:0]  rx_state;
    reg [7:0]  rx_shift;
    reg [2:0]  rx_bit_cnt;
    reg [10:0] rx_baud_cnt;

    // -------------------------------------------------------------------------
    // TX Logic:
    //   Host shifts 8 bits LSB-first on tx_data while tx_ready=1 & tx_busy=0.
    //   Once 8 bits are loaded, transmits 8N1 frame on uart_tx at 4800 bps.
    // -------------------------------------------------------------------------
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            tx_state    <= TX_IDLE;
            tx_shift    <= 8'd0;
            tx_load_cnt <= 3'd0;
            tx_bit_cnt  <= 3'd0;
            tx_baud_cnt <= 11'd0;
            uart_tx     <= 1'b1;
            tx_busy     <= 1'b0;
        end else if (en) begin
            case (tx_state)
                TX_IDLE: begin
                    uart_tx <= 1'b1;
                    tx_busy <= 1'b0;
                    if (tx_ready) begin
                        tx_shift <= {tx_data, tx_shift[7:1]};
                        if (tx_load_cnt == 3'd7) begin
                            tx_load_cnt <= 3'd0;
                            tx_baud_cnt <= 11'd0;
                            tx_bit_cnt  <= 3'd0;
                            tx_busy     <= 1'b1;
                            uart_tx     <= 1'b0; // Start bit
                            tx_state    <= TX_START;
                        end else begin
                            tx_load_cnt <= tx_load_cnt + 3'd1;
                        end
                    end
                end

                TX_START: begin
                    uart_tx <= 1'b0;
                    tx_busy <= 1'b1;
                    if (tx_baud_cnt == BAUD_LAST) begin
                        tx_baud_cnt <= 11'd0;
                        uart_tx     <= tx_shift[0];
                        tx_shift    <= {1'b0, tx_shift[7:1]};
                        tx_bit_cnt  <= 3'd0;
                        tx_state    <= TX_DATA;
                    end else begin
                        tx_baud_cnt <= tx_baud_cnt + 11'd1;
                    end
                end

                TX_DATA: begin
                    tx_busy <= 1'b1;
                    if (tx_baud_cnt == BAUD_LAST) begin
                        tx_baud_cnt <= 11'd0;
                        if (tx_bit_cnt == 3'd7) begin
                            uart_tx  <= 1'b1; // Stop bit
                            tx_state <= TX_STOP;
                        end else begin
                            uart_tx    <= tx_shift[0];
                            tx_shift   <= {1'b0, tx_shift[7:1]};
                            tx_bit_cnt <= tx_bit_cnt + 3'd1;
                        end
                    end else begin
                        tx_baud_cnt <= tx_baud_cnt + 11'd1;
                    end
                end

                TX_STOP: begin
                    uart_tx <= 1'b1;
                    if (tx_baud_cnt == BAUD_LAST) begin
                        tx_baud_cnt <= 11'd0;
                        tx_busy     <= 1'b0;
                        tx_state    <= TX_IDLE;
                    end else begin
                        tx_baud_cnt <= tx_baud_cnt + 11'd1;
                    end
                end

                default: begin
                    tx_state <= TX_IDLE;
                    uart_tx  <= 1'b1;
                    tx_busy  <= 1'b0;
                end
            endcase
        end
    end

    // -------------------------------------------------------------------------
    // RX Input Synchronizer (2-FF + edge detector)
    // -------------------------------------------------------------------------
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            rx_sync1 <= 1'b1;
            rx_sync2 <= 1'b1;
            rx_prev  <= 1'b1;
        end else begin
            rx_sync1 <= uart_rx;
            rx_sync2 <= rx_sync1;
            rx_prev  <= rx_sync2;
        end
    end

    // -------------------------------------------------------------------------
    // RX Logic:
    //   Receives 8N1 frame on uart_rx at 4800 bps.
    //   On valid stop bit, asserts rx_done=1 for 8 clock cycles while shifting
    //   the received byte out LSB-first on rx_data. On invalid stop bit,
    //   asserts rx_error=1.
    // -------------------------------------------------------------------------
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            rx_state    <= RX_IDLE;
            rx_shift    <= 8'd0;
            rx_bit_cnt  <= 3'd0;
            rx_baud_cnt <= 11'd0;
            rx_data     <= 1'b0;
            rx_done     <= 1'b0;
            rx_error    <= 1'b0;
        end else if (en) begin
            case (rx_state)
                RX_IDLE: begin
                    rx_done <= 1'b0;
                    rx_data <= 1'b0;
                    if (rx_prev && !rx_sync2) begin
                        rx_baud_cnt <= 11'd0;
                        rx_state    <= RX_START;
                    end
                end

                RX_START: begin
                    if (rx_baud_cnt == BAUD_HALF) begin
                        rx_baud_cnt <= 11'd0;
                        if (!rx_sync2) begin
                            rx_bit_cnt <= 3'd0;
                            rx_state   <= RX_DATA;
                        end else begin
                            rx_state <= RX_IDLE;
                        end
                    end else begin
                        rx_baud_cnt <= rx_baud_cnt + 11'd1;
                    end
                end

                RX_DATA: begin
                    if (rx_baud_cnt == BAUD_LAST) begin
                        rx_baud_cnt <= 11'd0;
                        rx_shift    <= {rx_sync2, rx_shift[7:1]};
                        if (rx_bit_cnt == 3'd7) begin
                            rx_state <= RX_STOP;
                        end else begin
                            rx_bit_cnt <= rx_bit_cnt + 3'd1;
                        end
                    end else begin
                        rx_baud_cnt <= rx_baud_cnt + 11'd1;
                    end
                end

                RX_STOP: begin
                    if (rx_baud_cnt == BAUD_LAST) begin
                        rx_baud_cnt <= 11'd0;
                        if (rx_sync2) begin
                            rx_error   <= 1'b0;
                            rx_done    <= 1'b1;
                            rx_data    <= rx_shift[0];
                            rx_shift   <= {1'b0, rx_shift[7:1]};
                            rx_bit_cnt <= 3'd0;
                            rx_state   <= RX_OUT;
                        end else begin
                            rx_error <= 1'b1;
                            rx_done  <= 1'b0;
                            rx_data  <= 1'b0;
                            rx_state <= RX_IDLE;
                        end
                    end else begin
                        rx_baud_cnt <= rx_baud_cnt + 11'd1;
                    end
                end

                RX_OUT: begin
                    if (rx_bit_cnt == 3'd7) begin
                        rx_done  <= 1'b0;
                        rx_data  <= 1'b0;
                        rx_state <= RX_IDLE;
                    end else begin
                        rx_done    <= 1'b1;
                        rx_data    <= rx_shift[0];
                        rx_shift   <= {1'b0, rx_shift[7:1]};
                        rx_bit_cnt <= rx_bit_cnt + 3'd1;
                    end
                end

                default: begin
                    rx_state <= RX_IDLE;
                    rx_done  <= 1'b0;
                    rx_data  <= 1'b0;
                end
            endcase
        end
    end

endmodule
