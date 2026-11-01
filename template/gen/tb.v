`timescale 1ns/1ps
module tb;
  reg clk = 0; always #1 clk = ~clk;
  integer errs = 0, x;
  reg [5:0] a_t6 = 0; wire [3:0] q_t6; reg [3:0] ref_t6 [0:63];
  reg [7:0] a_t8 = 0; wire [3:0] q_t8; reg [3:0] ref_t8 [0:255];
  top dut (.clk(clk), .a_t6(a_t6), .q_t6(q_t6), .a_t8(a_t8), .q_t8(q_t8));
  initial begin
    #300;
    $readmemh("ref_t6.hex", ref_t6);
    $readmemh("ref_t8.hex", ref_t8);
    for (x = 0; x < 256; x = x + 1) begin
      @(negedge clk);
      a_t6 = x % 64;
      a_t8 = x % 256;
      @(posedge clk); @(posedge clk); #0.5;
      if (q_t6 !== ref_t6[x % 64]) begin errs = errs + 1; if (errs < 10) $display("MISMATCH t6 addr=%0d got=%h want=%h", x % 64, q_t6, ref_t6[x % 64]); end
      if (q_t8 !== ref_t8[x % 256]) begin errs = errs + 1; if (errs < 10) $display("MISMATCH t8 addr=%0d got=%h want=%h", x % 256, q_t8, ref_t8[x % 256]); end
    end
    $display("SWEEP DONE: %0d addresses x %d tables, mismatches=%0d", 256, 2, errs);
    if (errs == 0) $display("RESULT: PASS"); else $display("RESULT: FAIL");
    $finish;
  end
endmodule
