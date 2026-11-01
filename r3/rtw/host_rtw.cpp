// host for rtw_axis (LUTRAM model, tables written at run time over a stream): mm2s_1 -> rtw_axis -> s2mm_1 for inference, mm2s_w -> rtw_axis for table writes.
// Usage: host_rtw design.xclbin expected_A.bin expected_B.bin     inputs/: in.bin (16 B per vector), wr_A.bin, wr_B.bin (16 B per table entry, see rtw_axis.v)
// Sequence: load xclbin; write tables A (timed); run, compare with expected_A; write tables B (timed); run, compare with expected_B.
// Exit 0 only if both comparisons have 0 mismatches. Based on r1/hw/host.cpp.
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
static long count_mism(const std::vector<char> &a, const std::vector<char> &b, int n) {
    long m = 0; const uint32_t *x = (const uint32_t *)a.data(), *y = (const uint32_t *)b.data();
    for (int i = 0; i < n; i++) if (x[i] != y[i]) m++;
    return m;
}

int main(int argc, char **argv) {
    if (argc != 4) { std::fprintf(stderr, "usage: host_rtw design.xclbin expected_A.bin expected_B.bin\n"); return 2; }
    try {
        auto in = slurp("inputs/in.bin");
        auto wrA = slurp("inputs/wr_A.bin"), wrB = slurp("inputs/wr_B.bin");
        const int n = in.size() / 16;
        auto eA = slurp(std::string("inputs/") + argv[2]), eB = slurp(std::string("inputs/") + argv[3]);
        if (eA.size() != (size_t)n * 4 || eB.size() != (size_t)n * 4) throw std::runtime_error("bad expected size");
        xrt::device device(0);
        auto t0 = std::chrono::steady_clock::now();
        auto uuid = device.load_xclbin(argv[1]);
        double load_ms = ms_since(t0);
        xrt::kernel mm2s(device, uuid, "mm2s:{mm2s_1}"), mmw(device, uuid, "mm2s:{mm2s_w}"), s2mm(device, uuid, "s2mm");
        xrt::bo bi(device, in.size(), mm2s.group_id(0)), bo(device, (size_t)n * 4, s2mm.group_id(0));
        xrt::bo bw(device, std::max(wrA.size(), wrB.size()), mmw.group_id(0));
        bi.write(in.data()); bi.sync(XCL_BO_SYNC_BO_TO_DEVICE);
        // ponytail: 10 s per run is far above the expected ms; a stall exits 3 instead of holding the shared gate
        auto waitT = [](xrt::run &r, const char *what) {
            if (r.wait(std::chrono::milliseconds(10000)) != ERT_CMD_STATE_COMPLETED) throw std::runtime_error(std::string("timeout in ") + what);
        };
        auto write_tables = [&](const std::vector<char> &w, double &sync_ms, double &run_ms) {
            auto t1 = std::chrono::steady_clock::now();
            bw.write(w.data(), w.size(), 0); bw.sync(XCL_BO_SYNC_BO_TO_DEVICE, w.size(), 0);
            sync_ms = ms_since(t1);
            auto t2 = std::chrono::steady_clock::now();
            xrt::run r(mmw); r.set_arg(0, bw); r.set_arg(2, (int)(w.size() / 16)); r.start(); waitT(r, "table write");
            run_ms = ms_since(t2);
        };
        auto infer = [&](std::vector<char> &out, double &ms) {
            auto t1 = std::chrono::steady_clock::now();
            xrt::run rs(s2mm), rm(mm2s);
            rs.set_arg(0, bo); rs.set_arg(2, n); rs.start();
            rm.set_arg(0, bi); rm.set_arg(2, n); rm.start();
            waitT(rm, "mm2s"); waitT(rs, "s2mm");
            ms = ms_since(t1);
            bo.sync(XCL_BO_SYNC_BO_FROM_DEVICE); out.resize((size_t)n * 4); bo.read(out.data());
        };
        double sA, rA, sB, rB, kA, kB; std::vector<char> oA, oB;
        write_tables(wrA, sA, rA); infer(oA, kA);
        long mA = count_mism(oA, eA, n), mAonB = count_mism(oA, eB, n);
        write_tables(wrB, sB, rB); infer(oB, kB);
        long mB = count_mism(oB, eB, n), mBonA = count_mism(oB, eA, n);
        bool pass = mA == 0 && mB == 0;
        std::ofstream f("metrics.txt");
        f << "xclbin_load_ms " << load_ms << "\nsamples " << n << "\nwrite_A_entries " << wrA.size() / 16 << "\nwrite_B_entries " << wrB.size() / 16
          << "\nwrite_A_sync_ms " << sA << "\nwrite_A_stream_ms " << rA << "\nwrite_B_sync_ms " << sB << "\nwrite_B_stream_ms " << rB
          << "\nrun_A_ms " << kA << "\nrun_B_ms " << kB << "\nmismatches_A " << mA << "\nmismatches_B " << mB
          << "\ncontrol_A_output_vs_expected_B " << mAonB << "\ncontrol_B_output_vs_expected_A " << mBonA << "\npass " << pass << "\n";
        std::printf("RESULT: %s load=%.1f ms write_A=%.3f ms (sync %.3f) write_B=%.3f ms (sync %.3f) n=%d mismatches_A=%ld mismatches_B=%ld control_AonB=%ld control_BonA=%ld\n",
                    pass ? "PASS" : "FAIL", load_ms, rA, sA, rB, sB, n, mA, mB, mAonB, mBonA);
        return pass ? 0 : 1;
    } catch (const std::exception &e) { std::fprintf(stderr, "host error: %s\n", e.what()); return 3; }
}
