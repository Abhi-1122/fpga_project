// XRT host: runs dloop on the device (hw or hw_emu) with N=1000 and checks every output.
#include <cstdio>
#include <vector>
#include <chrono>
#include "xrt/xrt_device.h"
#include "xrt/xrt_kernel.h"
#include "xrt/xrt_bo.h"
int main(int argc, char **argv) {
    const char *xclbin = argc > 1 ? argv[1] : "dloop.xclbin";
    const int n = 1000;
    xrt::device dev(0);
    auto uuid = dev.load_xclbin(xclbin);
    xrt::kernel k(dev, uuid, "dloop");
    xrt::bo bin(dev, n * sizeof(int), k.group_id(0));
    xrt::bo bout(dev, n * sizeof(int), k.group_id(1));
    int *in = bin.map<int *>(), *out = bout.map<int *>();
    for (int j = 0; j < n; j++) in[j] = (j * 37) % 101 - 50;
    bin.sync(XCL_BO_SYNC_BO_TO_DEVICE);
    auto t0 = std::chrono::steady_clock::now();
    auto run = k(bin, bout, n);
    run.wait();
    auto t1 = std::chrono::steady_clock::now();
    bout.sync(XCL_BO_SYNC_BO_FROM_DEVICE);
    int err = 0;
    for (int i = 0; i < n; i++) {
        int ref = 0;
        for (int j = 0; j < n; j++) ref += in[j] * ((i + j) % 7);
        if (out[i] != ref && err++ < 5) printf("MISMATCH i=%d got %d ref %d\n", i, out[i], ref);
    }
    printf("kernel time: %.3f ms\n", std::chrono::duration<double, std::milli>(t1 - t0).count());
    printf(err ? "TEST FAILED (%d errors)\n" : "TEST PASSED\n", err);
    return err != 0;
}
