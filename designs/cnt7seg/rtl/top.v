// =============================================================================
// Module: top (tr_1um_cnt7seg)
// Description: 4-bit Synchronous Up/Down Hexadecimal Counter with
//              Active-High 7-Segment LED Decoder for OpenSUSI TR-1um PDK.
// =============================================================================

module top (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       en,
    input  wire       up_dn,
    input  wire       clr,
    output reg  [6:0] seg,
    output wire       tc,
    output wire       zero
);

    reg [3:0] count;

    // 4-bit synchronous up/down counter with async active-low reset
    // and priority synchronous clear
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            count <= 4'h0;
        end else if (clr) begin
            count <= 4'h0;
        end else if (en) begin
            if (up_dn) begin
                count <= count + 4'd1;
            end else begin
                count <= count - 4'd1;
            end
        end
    end

    // Zero and terminal count status flags
    assign zero = (count == 4'h0);
    assign tc   = en & (~clr) & ((up_dn & (count == 4'hF)) | ((~up_dn) & (count == 4'h0)));

    // Active-high 7-segment hexadecimal decoder: seg[6:0] = {g, f, e, d, c, b, a}
    always @(*) begin
        case (count)
            4'h0:    seg = 7'b011_1111; // 0
            4'h1:    seg = 7'b000_0110; // 1
            4'h2:    seg = 7'b101_1011; // 2
            4'h3:    seg = 7'b100_1111; // 3
            4'h4:    seg = 7'b110_0110; // 4
            4'h5:    seg = 7'b110_1101; // 5
            4'h6:    seg = 7'b111_1101; // 6
            4'h7:    seg = 7'b000_0111; // 7
            4'h8:    seg = 7'b111_1111; // 8
            4'h9:    seg = 7'b110_1111; // 9
            4'hA:    seg = 7'b111_0111; // A
            4'hB:    seg = 7'b111_1100; // b
            4'hC:    seg = 7'b011_1001; // C
            4'hD:    seg = 7'b101_1110; // d
            4'hE:    seg = 7'b111_1001; // E
            4'hF:    seg = 7'b111_0001; // F
            default: seg = 7'b011_1111;
        endcase
    end

endmodule
