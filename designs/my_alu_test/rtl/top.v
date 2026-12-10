// =============================================================================
// OpenSUSI TR-1um MPW Design — my_alu_test
// Module : top (4-bit Registered ALU & Accumulator)
// Target : TR-1um 1.0 um CMOS (tr1um_os_sc_11t, 10 MHz)
// =============================================================================

module top (
    input  wire clk,
    input  wire rst_n,
    input  wire en,
    input  wire op_0,
    input  wire op_1,
    input  wire in_0,
    input  wire in_1,
    input  wire in_2,
    input  wire in_3,
    output wire out_0,
    output wire out_1,
    output wire out_2,
    output wire out_3,
    output reg  carry
);

    wire [1:0] op;
    wire [3:0] in_data;
    reg  [3:0] acc;
    reg  [4:0] alu_res;

    assign op      = {op_1, op_0};
    assign in_data = {in_3, in_2, in_1, in_0};

    assign out_0 = acc[0];
    assign out_1 = acc[1];
    assign out_2 = acc[2];
    assign out_3 = acc[3];

    always @(*) begin
        alu_res = 5'd0;
        case (op)
            2'b00:   alu_res = {1'b0, acc} + {1'b0, in_data};        // ADD
            2'b01:   alu_res = {1'b0, acc} - {1'b0, in_data};        // SUB (MSB = borrow)
            2'b10:   alu_res = {1'b0, acc ^ in_data};                // XOR
            default: alu_res = {acc[3], acc[2:0], in_data[0]};       // ROL + LSB inject
        endcase
    end

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            acc   <= 4'h0;
            carry <= 1'b0;
        end else if (en) begin
            acc   <= alu_res[3:0];
            carry <= alu_res[4];
        end
    end

endmodule
