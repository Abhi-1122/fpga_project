// data movers for the free-running kan_axis RTL kernel
#include <ap_int.h>
#include <hls_stream.h>
extern "C" void mm2s(const ap_uint<128> *in, hls::stream<ap_uint<128>> &s, int n) {
#pragma HLS INTERFACE m_axi port=in offset=slave bundle=gmem
#pragma HLS INTERFACE axis port=s
  for (int i = 0; i < n; i++) {
#pragma HLS PIPELINE II=1
    s.write(in[i]);
  }
}
extern "C" void s2mm(ap_uint<32> *out, hls::stream<ap_uint<32>> &s, int n) {
#pragma HLS INTERFACE m_axi port=out offset=slave bundle=gmem
#pragma HLS INTERFACE axis port=s
  for (int i = 0; i < n; i++) {
#pragma HLS PIPELINE II=1
    out[i] = s.read();
  }
}
