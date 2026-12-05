// =============================================================================
// Design: c4003 — Intel 4003 10-bit Serial-in / Parallel-out Shift Register
//                 with 2-Stage Registered Output Pipeline
// Target PDK: OpenSUSI TR-1um (1.0 um CMOS, 2M, 5.0 V, tr1um_os_sc_11t)
// =============================================================================

module top (
    input  wire clk,
    input  wire din,
    input  wire ein,
    output wire q_0,
    output wire q_1,
    output wire q_2,
    output wire q_3,
    output wire q_4,
    output wire q_5,
    output wire q_6,
    output wire q_7,
    output wire q_8,
    output wire q_9,
    output wire out
);

    wire clk_int;
    wire din_int;
    wire ein_int;

`ifdef SYNTHESIS
    // Pass all input signals through Schmitt-trigger buffers (tr1um_os_sc_11t__BUFTH)
    (* keep *) tr1um_os_sc_11t__BUFTH u_bufth_clk (.A(clk), .Y(clk_int));
    (* keep *) tr1um_os_sc_11t__BUFTH u_bufth_din (.A(din), .Y(din_int));
    (* keep *) tr1um_os_sc_11t__BUFTH u_bufth_ein (.A(ein), .Y(ein_int));

    // Direct instantiation of reset-less tr1um_os_sc_11t__DFF cells:
    // The 4003 pinout uses all 14 signal pads (no rst_n pin) and TR-1um has
    // tie_cells_supported: false, so using DFF avoids DFFRB with a floating RSTB.
    wire [9:0] sr_q;
    wire [9:0] sr_qb_unused;

    tr1um_os_sc_11t__DFF u_dff_0 (.CK(clk_int), .D(din_int), .Q(sr_q[0]), .QB(sr_qb_unused[0]));
    tr1um_os_sc_11t__DFF u_dff_1 (.CK(clk_int), .D(sr_q[0]), .Q(sr_q[1]), .QB(sr_qb_unused[1]));
    tr1um_os_sc_11t__DFF u_dff_2 (.CK(clk_int), .D(sr_q[1]), .Q(sr_q[2]), .QB(sr_qb_unused[2]));
    tr1um_os_sc_11t__DFF u_dff_3 (.CK(clk_int), .D(sr_q[2]), .Q(sr_q[3]), .QB(sr_qb_unused[3]));
    tr1um_os_sc_11t__DFF u_dff_4 (.CK(clk_int), .D(sr_q[3]), .Q(sr_q[4]), .QB(sr_qb_unused[4]));
    tr1um_os_sc_11t__DFF u_dff_5 (.CK(clk_int), .D(sr_q[4]), .Q(sr_q[5]), .QB(sr_qb_unused[5]));
    tr1um_os_sc_11t__DFF u_dff_6 (.CK(clk_int), .D(sr_q[5]), .Q(sr_q[6]), .QB(sr_qb_unused[6]));
    tr1um_os_sc_11t__DFF u_dff_7 (.CK(clk_int), .D(sr_q[6]), .Q(sr_q[7]), .QB(sr_qb_unused[7]));
    tr1um_os_sc_11t__DFF u_dff_8 (.CK(clk_int), .D(sr_q[7]), .Q(sr_q[8]), .QB(sr_qb_unused[8]));
    tr1um_os_sc_11t__DFF u_dff_9 (.CK(clk_int), .D(sr_q[8]), .Q(sr_q[9]), .QB(sr_qb_unused[9]));

    // Enable-gated parallel outputs (active-high ein) before output register stage
    wire [9:0] q_next;
    assign q_next[0] = sr_q[0] & ein_int;
    assign q_next[1] = sr_q[1] & ein_int;
    assign q_next[2] = sr_q[2] & ein_int;
    assign q_next[3] = sr_q[3] & ein_int;
    assign q_next[4] = sr_q[4] & ein_int;
    assign q_next[5] = sr_q[5] & ein_int;
    assign q_next[6] = sr_q[6] & ein_int;
    assign q_next[7] = sr_q[7] & ein_int;
    assign q_next[8] = sr_q[8] & ein_int;
    assign q_next[9] = sr_q[9] & ein_int;

    // Output register stage 1: first latch on posedge clk_int
    wire [9:0] q_reg1;
    wire [9:0] q_reg1_qb_unused;
    wire       out_reg1;
    wire       out_reg1_qb_unused;

    tr1um_os_sc_11t__DFF u_out1_dff_0   (.CK(clk_int), .D(q_next[0]), .Q(q_reg1[0]), .QB(q_reg1_qb_unused[0]));
    tr1um_os_sc_11t__DFF u_out1_dff_1   (.CK(clk_int), .D(q_next[1]), .Q(q_reg1[1]), .QB(q_reg1_qb_unused[1]));
    tr1um_os_sc_11t__DFF u_out1_dff_2   (.CK(clk_int), .D(q_next[2]), .Q(q_reg1[2]), .QB(q_reg1_qb_unused[2]));
    tr1um_os_sc_11t__DFF u_out1_dff_3   (.CK(clk_int), .D(q_next[3]), .Q(q_reg1[3]), .QB(q_reg1_qb_unused[3]));
    tr1um_os_sc_11t__DFF u_out1_dff_4   (.CK(clk_int), .D(q_next[4]), .Q(q_reg1[4]), .QB(q_reg1_qb_unused[4]));
    tr1um_os_sc_11t__DFF u_out1_dff_5   (.CK(clk_int), .D(q_next[5]), .Q(q_reg1[5]), .QB(q_reg1_qb_unused[5]));
    tr1um_os_sc_11t__DFF u_out1_dff_6   (.CK(clk_int), .D(q_next[6]), .Q(q_reg1[6]), .QB(q_reg1_qb_unused[6]));
    tr1um_os_sc_11t__DFF u_out1_dff_7   (.CK(clk_int), .D(q_next[7]), .Q(q_reg1[7]), .QB(q_reg1_qb_unused[7]));
    tr1um_os_sc_11t__DFF u_out1_dff_8   (.CK(clk_int), .D(q_next[8]), .Q(q_reg1[8]), .QB(q_reg1_qb_unused[8]));
    tr1um_os_sc_11t__DFF u_out1_dff_9   (.CK(clk_int), .D(q_next[9]), .Q(q_reg1[9]), .QB(q_reg1_qb_unused[9]));
    tr1um_os_sc_11t__DFF u_out1_dff_out (.CK(clk_int), .D(sr_q[9]),   .Q(out_reg1),  .QB(out_reg1_qb_unused));

    // Output register stage 2: second latch on posedge clk_int
    wire [9:0] q_reg2;
    wire [9:0] q_reg2_qb_unused;
    wire       out_reg2;
    wire       out_reg2_qb_unused;

    tr1um_os_sc_11t__DFF u_out2_dff_0   (.CK(clk_int), .D(q_reg1[0]), .Q(q_reg2[0]), .QB(q_reg2_qb_unused[0]));
    tr1um_os_sc_11t__DFF u_out2_dff_1   (.CK(clk_int), .D(q_reg1[1]), .Q(q_reg2[1]), .QB(q_reg2_qb_unused[1]));
    tr1um_os_sc_11t__DFF u_out2_dff_2   (.CK(clk_int), .D(q_reg1[2]), .Q(q_reg2[2]), .QB(q_reg2_qb_unused[2]));
    tr1um_os_sc_11t__DFF u_out2_dff_3   (.CK(clk_int), .D(q_reg1[3]), .Q(q_reg2[3]), .QB(q_reg2_qb_unused[3]));
    tr1um_os_sc_11t__DFF u_out2_dff_4   (.CK(clk_int), .D(q_reg1[4]), .Q(q_reg2[4]), .QB(q_reg2_qb_unused[4]));
    tr1um_os_sc_11t__DFF u_out2_dff_5   (.CK(clk_int), .D(q_reg1[5]), .Q(q_reg2[5]), .QB(q_reg2_qb_unused[5]));
    tr1um_os_sc_11t__DFF u_out2_dff_6   (.CK(clk_int), .D(q_reg1[6]), .Q(q_reg2[6]), .QB(q_reg2_qb_unused[6]));
    tr1um_os_sc_11t__DFF u_out2_dff_7   (.CK(clk_int), .D(q_reg1[7]), .Q(q_reg2[7]), .QB(q_reg2_qb_unused[7]));
    tr1um_os_sc_11t__DFF u_out2_dff_8   (.CK(clk_int), .D(q_reg1[8]), .Q(q_reg2[8]), .QB(q_reg2_qb_unused[8]));
    tr1um_os_sc_11t__DFF u_out2_dff_9   (.CK(clk_int), .D(q_reg1[9]), .Q(q_reg2[9]), .QB(q_reg2_qb_unused[9]));
    tr1um_os_sc_11t__DFF u_out2_dff_out (.CK(clk_int), .D(out_reg1),  .Q(out_reg2),  .QB(out_reg2_qb_unused));
`else
    assign clk_int = clk;
    assign din_int = din;
    assign ein_int = ein;

    reg [9:0] sr_q;
    reg [9:0] q_reg1;
    reg [9:0] q_reg2;
    reg       out_reg1;
    reg       out_reg2;

    wire [9:0] q_next = sr_q & {10{ein_int}};

    always @(posedge clk_int) begin
        sr_q     <= {sr_q[8:0], din_int};
        q_reg1   <= q_next;
        out_reg1 <= sr_q[9];
        q_reg2   <= q_reg1;
        out_reg2 <= out_reg1;
    end
`endif

    // 2-stage registered parallel outputs
    assign q_0 = q_reg2[0];
    assign q_1 = q_reg2[1];
    assign q_2 = q_reg2[2];
    assign q_3 = q_reg2[3];
    assign q_4 = q_reg2[4];
    assign q_5 = q_reg2[5];
    assign q_6 = q_reg2[6];
    assign q_7 = q_reg2[7];
    assign q_8 = q_reg2[8];
    assign q_9 = q_reg2[9];

    // 2-stage registered serial cascade output
    assign out = out_reg2;

endmodule
