`timescale 1ns/1ps

module top (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       start,
    input  wire [3:0] tx_data,
    output reg        sclk,
    output reg        mosi,
    output reg        cs_n,
    output reg        busy,
    output reg        done
);

    reg [2:0] shift_reg;
    reg [1:0] bit_cnt;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            sclk      <= 1'b0;
            mosi      <= 1'b0;
            cs_n      <= 1'b1;
            busy      <= 1'b0;
            done      <= 1'b0;
            shift_reg <= 3'b000;
            bit_cnt   <= 2'd0;
        end else begin
            done <= 1'b0;

            if (!busy) begin
                if (start) begin
                    busy      <= 1'b1;
                    cs_n      <= 1'b0;
                    sclk      <= 1'b0;
                    mosi      <= tx_data[3];
                    shift_reg <= tx_data[2:0];
                    bit_cnt   <= 2'd0;
                end
            end else begin
                if (!sclk) begin
                    // Rising edge of sclk: slave samples mosi (Mode 0)
                    sclk <= 1'b1;
                end else begin
                    // Falling edge of sclk: shift next bit or finish frame
                    sclk <= 1'b0;
                    if (bit_cnt == 2'd3) begin
                        busy <= 1'b0;
                        cs_n <= 1'b1;
                        mosi <= 1'b0;
                        done <= 1'b1;
                    end else begin
                        mosi      <= shift_reg[2];
                        shift_reg <= {shift_reg[1:0], 1'b0};
                        bit_cnt   <= bit_cnt + 2'd1;
                    end
                end
            end
        end
    end

endmodule
