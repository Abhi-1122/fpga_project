`timescale 1ns/1ps
// behavioural test of rtw_axis: write tables A over the write stream (random gaps), stream inputs with random gaps and output backpressure, compare with golden A;
// write tables B, repeat with golden B; negative control: B-run outputs vs golden A. Files: wrA.hex wrB.hex (128-bit beats), in.hex (128-bit), outA.hex outB.hex (32-bit).
module tb;
  parameter NV = 2000;
  reg clk = 0; always #1.665 clk = ~clk;
  reg rst_n = 0;
  reg [127:0] wrm [0:@NWMAX@-1]; reg [127:0] inm [0:NV-1]; reg [31:0] oa [0:NV-1]; reg [31:0] ob [0:NV-1];
  integer nwa, nwb, seed = 7, acc = 0, o = 0, mmA = 0, mmB = 0, mmX = 0, phase = 0, wi = 0, wn = 0;
  reg [127:0] tdata = 0, wdata = 0; reg tvalid = 0, wvalid = 0, oready = 0;
  wire tready, wready, ovalid; wire [31:0] odata;
  rtw_axis dut (.ap_clk(clk), .ap_rst_n(rst_n), .s_axis_tdata(tdata), .s_axis_tvalid(tvalid), .s_axis_tready(tready),
    .s_wr_axis_tdata(wdata), .s_wr_axis_tvalid(wvalid), .s_wr_axis_tready(wready),
    .m_axis_tdata(odata), .m_axis_tvalid(ovalid), .m_axis_tready(oready));
  reg [127:0] wa [0:@NW@-1]; reg [127:0] wb [0:@NW@-1];
  integer j, k;
  initial begin
    $readmemh("wrA.hex", wa); $readmemh("wrB.hex", wb); $readmemh("in.hex", inm); $readmemh("outA.hex", oa); $readmemh("outB.hex", ob);
    #20 rst_n = 1;
    for (phase = 0; phase < 2; phase = phase + 1) begin
      // table writes with random gaps
      for (j = 0; j < @NW@; j = j + 1) begin
        @(posedge clk); while (($random(seed) & 3) == 0) begin wvalid <= 0; @(posedge clk); end
        wvalid <= 1; wdata <= phase ? wb[j] : wa[j];
      end
      @(posedge clk); wvalid <= 0; repeat (20) @(posedge clk);
      // inference
      acc = 0; o = 0;
      while (o < NV) begin
        @(posedge clk);
        if (tvalid && tready) acc = acc + 1;
        if (!tvalid || tready) begin
          if (acc < NV && ($random(seed) & 3) != 0) begin tvalid <= 1; tdata <= inm[acc]; end else tvalid <= 0;
        end
        oready <= ($random(seed) & 3) != 0;
        if (ovalid && oready) begin
          if (phase == 0) begin if (odata !== oa[o]) mmA = mmA + 1; end
          else begin if (odata !== ob[o]) mmB = mmB + 1; if (odata !== oa[o]) mmX = mmX + 1; end
          o = o + 1;
        end
      end
      tvalid <= 0; repeat (20) @(posedge clk);
    end
    $display("RESULT rtw_axis compared=%0d mismatches_A=%0d mismatches_B=%0d control_B_vs_A=%0d", NV, mmA, mmB, mmX);
    $finish;
  end
endmodule
