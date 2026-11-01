#include <cstdio>
extern "C" void dloop(const int *in, int *out, int n);
int main() {
    const int n = 1000;
    static int in[n], out[n];
    for (int k = 0; k < n; k++) in[k] = (k * 37) % 101 - 50;
    dloop(in, out, n);
    int err = 0;
    for (int i = 0; i < n; i++) {
        int ref = 0;
        for (int j = 0; j < n; j++) ref += in[j] * ((i + j) % 7);
        if (out[i] != ref && err++ < 5) printf("MISMATCH i=%d got %d ref %d\n", i, out[i], ref);
    }
    printf(err ? "TEST FAILED\n" : "TEST PASSED\n");
    return err != 0;
}
