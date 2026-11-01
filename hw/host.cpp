// host for kan_axis: mm2s -> kan_axis (free-running RTL) -> s2mm. Usage: host xclbin expected1.bin [expected2.bin ...]
#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <iterator>
#include <string>
#include <vector>
#include "xrt/xrt_bo.h"
#include "xrt/xrt_device.h"
#include "xrt/xrt_kernel.h"

static double ms_since(std::chrono::steady_clock::time_point t0) {
    return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
}
static std::vector<char> slurp(const std::string &p) {
    std::ifstream f(p, std::ios::binary);
    if (!f) throw std::runtime_error("cannot open " + p);
    return std::vector<char>(std::istreambuf_iterator<char>(f), {});
}

int main(int argc, char **argv) {
    if (argc < 3) { std::fprintf(stderr, "usage: host xclbin expected1.bin [expected2.bin ...]\n"); return 2; }
    try {
        auto in = slurp("inputs/in.bin");
        const int n = in.size() / 16;
        std::vector<std::vector<char>> exp;
        for (int i = 2; i < argc; i++) {
            exp.push_back(slurp(std::string("inputs/") + argv[i] ));
            if (exp.back().size() != (size_t)n * 4) throw std::runtime_error("bad expected size");
        }
        xrt::device device(0);
        auto t0 = std::chrono::steady_clock::now();
        auto uuid = device.load_xclbin(argv[1]);
        double load_ms = ms_since(t0);
        xrt::kernel mm2s(device, uuid, "mm2s"), s2mm(device, uuid, "s2mm");
        xrt::bo bi(device, in.size(), mm2s.group_id(0)), bo(device, (size_t)n * 4, s2mm.group_id(0));
        bi.write(in.data()); bi.sync(XCL_BO_SYNC_BO_TO_DEVICE);
        std::vector<double> t;
        for (int r = 0; r < 11; r++) {  // run 0 = warm-up
            auto t1 = std::chrono::steady_clock::now();
            xrt::run rs(s2mm), rm(mm2s);      // stream args (index 1) are not set
            rs.set_arg(0, bo); rs.set_arg(2, n); rs.start();
            rm.set_arg(0, bi); rm.set_arg(2, n); rm.start();
            rm.wait(); rs.wait();
            if (r) t.push_back(ms_since(t1));
        }
        bo.sync(XCL_BO_SYNC_BO_FROM_DEVICE);
        std::vector<char> out(n * 4); bo.read(out.data());
        std::sort(t.begin(), t.end());
        double med = t[t.size() / 2];
        { std::ofstream f("out.bin", std::ios::binary); f.write(out.data(), out.size()); }
        std::vector<long> mm;
        for (auto &e : exp) {
            long m = 0; const uint32_t *a = (const uint32_t *)out.data(), *b = (const uint32_t *)e.data();
            for (int i = 0; i < n; i++) if (a[i] != b[i]) m++;
            mm.push_back(m);
        }
        std::ofstream f("metrics.txt");
        f << "xclbin_load_ms " << load_ms << "\nkernel_ms_median " << med << "\nkernel_ms_min " << t.front()
          << "\nsamples " << n << "\nmsamples_per_s " << n / med / 1e3 << "\n";
        for (size_t i = 0; i < mm.size(); i++) f << "mismatches_" << argv[i + 2] << " " << mm[i] << "\n";
        f << "pass " << (mm[0] == 0) << "\n";
        std::printf("RESULT: %s load=%.1f ms kernel_median=%.3f ms n=%d", mm[0] == 0 ? "PASS" : "FAIL", load_ms, med, n);
        for (size_t i = 0; i < mm.size(); i++) std::printf(" mismatches[%s]=%ld", argv[i + 2], mm[i]);
        std::printf("\n");
        return mm[0] == 0 ? 0 : 1;
    } catch (const std::exception &e) { std::fprintf(stderr, "host error: %s\n", e.what()); return 3; }
}
