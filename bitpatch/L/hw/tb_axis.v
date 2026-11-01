`timescale 1ns/1ps
// streams in.hex through kan_axis with random input gaps and random output backpressure
module tb;
  reg clk = 0; always #1.665 clk = ~clk;
  reg rst_n = 0;
  reg [127:0] in_mem [0:65535];
  integer N, acc = 0, acc_n, o = 0, fd, seed = 99;
  reg [127:0] tdata = 0; reg tvalid = 0, oready = 0;
  wire tready, ovalid; wire [31:0] odata;
  kan_axis dut (.ap_clk(clk), .ap_rst_n(rst_n), .s_axis_tdata(tdata), .s_axis_tvalid(tvalid),
    .s_axis_tready(tready), .m_axis_tdata(odata), .m_axis_tvalid(ovalid), .m_axis_tready(oready));
  initial begin
    if (!$value$plusargs("N=%d", N)) N = 65536;
    if (!$value$plusargs("SEED=%d", seed)) seed = 99;
    $readmemh("in.hex", in_mem);
    fd = $fopen("out.hex", "w");
    #20 rst_n = 1;
  end
  always @(posedge clk) if (rst_n) begin
    acc_n = acc + (tvalid && tready);
    acc <= acc_n;
    if (!tvalid || tready) begin
      if (acc_n < N && ($random(seed) & 3) != 0) begin tvalid <= 1; tdata <= in_mem[acc_n]; end
      else tvalid <= 0;
    end
    oready <= ($random(seed) & 3) != 0;
    if (ovalid && oready) begin
      $fdisplay(fd, "%h", odata); o = o + 1;
      if (o == N) begin $fclose(fd); $display("TB DONE %0d", N); $finish; end
    end
  end
endmodule
