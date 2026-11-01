`timescale 1ns/1ps
// AXI-stream wrapper around the architecture-L `top` (families/simplified/ir.py emit_rtl). Copy of hw/kan_axis.v with the widths of L:
// 16 inputs x 3 bit = 48 bit (low bits of the 128-bit word), 5 outputs x 4 bit = 20 bit, core latency D = 5 (input reg + 4 layers).
module kan_axis #(parameter D = 5) (
  input          ap_clk, input ap_rst_n,
  input  [127:0] s_axis_tdata, input s_axis_tvalid, output s_axis_tready,
  output [31:0]  m_axis_tdata, output m_axis_tvalid, input m_axis_tready);
  reg  [47:0] din;
  wire [19:0] dout;
  top dut (.clk(ap_clk), .din(din), .dout(dout));
  reg [D:0] vp;                         // vp[k]: din accepted k+1 edges ago was valid
  reg [19:0] mem [0:63];
  reg [6:0] wp, rp, occ;                // occ = accepted - popped (in flight + queued)
  wire acc = s_axis_tvalid & s_axis_tready, pop = m_axis_tvalid & m_axis_tready;
  assign s_axis_tready = occ < 7'd40;
  assign m_axis_tvalid = wp != rp;
  assign m_axis_tdata  = {12'b0, mem[rp[5:0]]};
  always @(posedge ap_clk) begin
    din <= s_axis_tdata[47:0];
    vp  <= {vp[D-1:0], acc};
    if (vp[D]) begin mem[wp[5:0]] <= dout; wp <= wp + 1; end
    if (pop) rp <= rp + 1;
    occ <= occ + acc - pop;
    if (!ap_rst_n) begin vp <= 0; wp <= 0; rp <= 0; occ <= 0; end
  end
endmodule
