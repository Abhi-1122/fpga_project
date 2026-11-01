// Smoke test: N x N double loop (N <= 1024, runtime).
// out[i] = sum_j in[j] * ((i + j) % 7)
#define NMAX 1024
extern "C" void dloop(const int *in, int *out, int n) {
#pragma HLS INTERFACE m_axi port=in  offset=slave bundle=gmem0 depth=1000
#pragma HLS INTERFACE m_axi port=out offset=slave bundle=gmem1 depth=1000
#pragma HLS INTERFACE s_axilite port=n
#pragma HLS INTERFACE s_axilite port=return
    int buf[NMAX];
    for (int j = 0; j < n; j++) {
#pragma HLS PIPELINE II=1
        buf[j] = in[j];
    }
    for (int i = 0; i < n; i++) {
        int acc = 0;
        for (int j = 0; j < n; j++) {
#pragma HLS PIPELINE II=1
            acc += buf[j] * ((i + j) % 7);
        }
        out[i] = acc;
    }
}
