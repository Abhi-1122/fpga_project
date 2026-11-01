// swap_host: load design.xclbin (template, Brand), run, check; then load inputs/next.xclbin (patched full xclbin or difference xclbin), run, check.
// Usage: swap_host design.xclbin next.xclbin expected_first.bin expected_second.bin
//   design.xclbin = argv[1] (the gate's name for the first xclbin), next.xclbin = argv[2], the expected files are passed by bare name (the host prefixes inputs/).
// Derived from r1/hw/host.cpp (same kernels mm2s/s2mm, same buffer protocol, in.bin 16 B per sample, out 4 B per sample).
// Timings (steady_clock, host wall time):
//   t_first_out   : first run (template) finished and output read back on the host
//   t_release     : time to destroy the kernels and buffers of the first design (an xclbin load needs the device free)
//   t_load        : device.load_xclbin(next.xclbin)
//   t_resetup     : kernel handles + buffers created and the input synced for the second design
//   t_first_second: from the end of the first run to the end of the first run of the second design (release + load + re-setup + run 0)
// Exit 0 only if the first output equals expected_first.bin and the second output equals expected_second.bin (0 mismatches each).
#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <iterator>
#include <memory>
#include <string>
#include <vector>
#include "xrt/xrt_bo.h"
#include "xrt/xrt_device.h"
#include "xrt/xrt_kernel.h"

using clk = std::chrono::steady_clock;
#include <cstring>
// libuuid is not linked by the gate build line: format and compare the 16 uuid bytes by hand
static std::string uid(const xrt::uuid &u) { char b[40]; const unsigned char *p = (const unsigned char *)u.get(); for (int i = 0; i < 16; i++) std::snprintf(b + 2 * i, 3, "%02x", p[i]); return b; }
static bool same_uid(const xrt::uuid &a, const xrt::uuid &b) { return std::memcmp(a.get(), b.get(), 16) == 0; }
static double ms(clk::time_point a, clk::time_point b) { return std::chrono::duration<double, std::milli>(b - a).count(); }
static std::vector<char> slurp(const std::string &p) {
    std::ifstream f(p, std::ios::binary);
    if (!f) throw std::runtime_error("cannot open " + p);
    return std::vector<char>(std::istreambuf_iterator<char>(f), {});
}
static long count_mismatch(const std::vector<char> &out, const std::vector<char> &exp, int n) {
    long m = 0; const uint32_t *a = (const uint32_t *)out.data(), *b = (const uint32_t *)exp.data();
    for (int i = 0; i < n; i++) if (a[i] != b[i]) m++;
    return m;
}

struct Design {
    std::unique_ptr<xrt::kernel> mm2s, s2mm;
    std::unique_ptr<xrt::bo> bi, bo;
};
static void setup(Design &d, xrt::device &dev, const xrt::uuid &uuid, const std::vector<char> &in, int n) {
    d.mm2s.reset(new xrt::kernel(dev, uuid, "mm2s")); d.s2mm.reset(new xrt::kernel(dev, uuid, "s2mm"));
    d.bi.reset(new xrt::bo(dev, in.size(), d.mm2s->group_id(0))); d.bo.reset(new xrt::bo(dev, (size_t)n * 4, d.s2mm->group_id(0)));
    d.bi->write(in.data()); d.bi->sync(XCL_BO_SYNC_BO_TO_DEVICE);
}
// runs the kernel pair `reps` times (run 0 is the first execution after setup), returns time of run 0 and the median of runs 1..reps-1
static void run(Design &d, int n, int reps, std::vector<char> &out, double &t_run0, double &t_med) {
    std::vector<double> t;
    for (int r = 0; r < reps; r++) {
        auto t1 = clk::now();
        xrt::run rs(*d.s2mm), rm(*d.mm2s);
        rs.set_arg(0, *d.bo); rs.set_arg(2, n); rs.start();
        rm.set_arg(0, *d.bi); rm.set_arg(2, n); rm.start();
        // ponytail: 10 s per run is far above the expected ms; a stall exits 3 instead of holding the shared gate
        if (rm.wait(std::chrono::milliseconds(10000)) != ERT_CMD_STATE_COMPLETED || rs.wait(std::chrono::milliseconds(10000)) != ERT_CMD_STATE_COMPLETED)
            throw std::runtime_error("kernel run timeout");
        double dt = ms(t1, clk::now());
        if (r == 0) t_run0 = dt; else t.push_back(dt);
    }
    d.bo->sync(XCL_BO_SYNC_BO_FROM_DEVICE);
    out.resize((size_t)n * 4); d.bo->read(out.data());
    std::sort(t.begin(), t.end()); t_med = t.empty() ? t_run0 : t[t.size() / 2];
}

int main(int argc, char **argv) {
    if (argc < 5) { std::fprintf(stderr, "usage: swap_host design.xclbin next.xclbin expected_first.bin expected_second.bin\n"); return 2; }
    try {
        auto in = slurp("inputs/in.bin");
        const int n = in.size() / 16;
        auto e1 = slurp(std::string("inputs/") + argv[3]), e2 = slurp(std::string("inputs/") + argv[4]);
        if (e1.size() != (size_t)n * 4 || e2.size() != (size_t)n * 4) throw std::runtime_error("bad expected size");
        xrt::device device(0);
        const std::string nextpath = std::string("inputs/") + argv[2];
        auto t0 = clk::now();
        auto uuid1 = device.load_xclbin(argv[1]);
        double load1 = ms(t0, clk::now());
        auto *d = new Design();
        setup(*d, device, uuid1, in, n);
        std::vector<char> out1; double r1_0, r1_med;
        run(*d, n, 11, out1, r1_0, r1_med);
        auto t_end_first = clk::now();                       // last output of the first design is on the host
        long mm1 = count_mismatch(out1, e1, n);
        std::printf("FIRST: uuid=%s load=%.1f ms run0=%.3f ms median=%.3f ms mismatches=%ld\n", uid(uuid1).c_str(), load1, r1_0, r1_med, mm1);
        std::fflush(stdout);
        { std::ofstream f("metrics_first.txt"); f << "first_load_ms " << load1 << "\nfirst_kernel_ms_median " << r1_med << "\nfirst_mismatches " << mm1 << "\n"; }   // survives a failed second load
        // ---- swap
        auto ts = clk::now();
        delete d; d = nullptr;                               // release kernels and buffers before the next load
        double rel = ms(ts, clk::now());
        auto tl = clk::now();
        auto uuid2 = device.load_xclbin(nextpath);
        double load2 = ms(tl, clk::now());
        auto tr = clk::now();
        d = new Design(); setup(*d, device, uuid2, in, n);
        double resetup = ms(tr, clk::now());
        std::vector<char> out2; double r2_0, r2_med;
        run(*d, n, 11, out2, r2_0, r2_med);
        // time of run 0 of the second design ends when the first output is complete; run() measured run 0 separately, so
        // t_first_second = release + load + re-setup + run 0
        double t_first_second = rel + load2 + resetup + r2_0;
        long mm2 = count_mismatch(out2, e2, n), mm2_other = count_mismatch(out2, e1, n);
        (void)t_end_first;
        std::printf("SECOND: uuid=%s same_uuid_as_first=%d load=%.1f ms release=%.1f ms resetup=%.1f ms run0=%.3f ms median=%.3f ms mismatches=%ld (vs first expected: %ld)\n",
                    uid(uuid2).c_str(), (int)same_uid(uuid1, uuid2), load2, rel, resetup, r2_0, r2_med, mm2, mm2_other);
        { std::ofstream f("out_first.bin", std::ios::binary); f.write(out1.data(), out1.size()); }
        { std::ofstream f("out_second.bin", std::ios::binary); f.write(out2.data(), out2.size()); }
        std::ofstream f("metrics.txt");
        f << "samples " << n << "\nfirst_load_ms " << load1 << "\nfirst_kernel_ms_median " << r1_med << "\nfirst_run0_ms " << r1_0 << "\nfirst_mismatches " << mm1
          << "\nsecond_release_ms " << rel << "\nsecond_load_ms " << load2 << "\nsecond_resetup_ms " << resetup << "\nsecond_run0_ms " << r2_0
          << "\nlast_first_output_to_first_second_output_ms " << t_first_second << "\nsecond_kernel_ms_median " << r2_med
          << "\nsecond_mismatches " << mm2 << "\nsecond_mismatches_vs_first_expected " << mm2_other
          << "\nsame_uuid " << (int)same_uid(uuid1, uuid2) << "\npass " << (mm1 == 0 && mm2 == 0) << "\n";
        std::printf("RESULT: %s first_mismatches=%ld second_mismatches=%ld swap_total=%.1f ms (release %.1f + load %.1f + resetup %.1f + run0 %.3f)\n",
                    (mm1 == 0 && mm2 == 0) ? "PASS" : "FAIL", mm1, mm2, t_first_second, rel, load2, resetup, r2_0);
        delete d;
        return (mm1 == 0 && mm2 == 0) ? 0 : 1;
    } catch (const std::exception &e) { std::fprintf(stderr, "host error: %s\n", e.what()); return 3; }
}
