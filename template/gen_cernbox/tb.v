`timescale 1ns/1ps
module tb;
  reg clk = 0; always #0.5 clk = ~clk;
  reg [127:0] din = 0; wire [29:0] dout;
  top dut (.clk(clk), .din_flat(din), .dout_flat(dout));
  integer i, k, fd, seed = 12345, nv = 20000; reg [1023:0] fn;
  initial begin
    if (!$value$plusargs("OUT=%s", fn)) fn = "out.log";
    fd = $fopen(fn, "w");
    #300;
    for (i = 0; i < nv + 40; i = i + 1) begin
      @(negedge clk);
      $fdisplay(fd, "%h", dout);
      for (k = 0; k < 128; k = k + 32) din[k +: 32] = $random(seed);
    end
    $fclose(fd); $display("TB DONE"); $finish;
  end
endmodule
