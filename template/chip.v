// Minimal I/O shell so the network can go through a full-chip implementation + bitstream.
// Serial in / serial out keeps the pin count at 4; the network itself is the unmodified KANELÉ top.
module chip #(parameter DIN_W = 96, DOUT_W = 30) (input clk, input sh, input sin, output sout);
  reg [DIN_W-1:0] din_r = 0; reg [DOUT_W-1:0] dout_r = 0; wire [DOUT_W-1:0] dout;
  always @(posedge clk) begin if (sh) din_r <= {din_r[DIN_W-2:0], sin}; dout_r <= dout; end
  top net (.clk(clk), .din_flat(din_r), .dout_flat(dout));
  assign sout = ^dout_r;
endmodule
