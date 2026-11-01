#!/usr/bin/env python3
"""Content-independent LUT-table template generator + INIT patch generator.

A table (k address bits, n data bits) becomes explicit LUT6 / MUXF7 / MUXF8 cells
(all DONT_TOUCH). Bigger tables (k>8) are 256-entry blocks (4 LUT6 + F7/F8) joined by
a fixed mux tree. Only the LUT6 INIT values depend on table contents.
Cell names are deterministic: <tbl>_b<bit>_l<slice>  -> patch script can find them.
"""
import random

PIN_LOCK = "I0:A1 I1:A2 I2:A3 I3:A4 I4:A5 I5:A6"
KMAX = 12


def nslices(k):
    return 1 if k <= 6 else 1 << (k - 6)


def lut_inits(table, k, n):
    """-> {(bit, slice): 64-bit INIT int}. table: list[2**k] of n-bit ints."""
    assert len(table) == 1 << k
    out = {}
    for b in range(n):
        for s in range(nslices(k)):
            v = 0
            for i in range(64):
                idx = (i % (1 << k)) if k < 6 else ((s << 6) | i)
                v |= ((table[idx] >> b) & 1) << i
            out[(b, s)] = v
    return out


def patch_tcl(name, table, k, n):
    lines = []
    for (b, s), v in sorted(lut_inits(table, k, n).items()):
        lines.append("set_property INIT 64'h%016X [get_cells -hier %s_b%d_l%d]" % (v, name, b, s))
    return "\n".join(lines) + "\n"


def table_module(name, k, n, table):
    """Verilog module: registered address -> template table -> registered output."""
    assert 1 <= k <= KMAX
    init = lut_inits(table, k, n)
    v = []
    v.append("module %s (input clk, input [%d:0] a, output reg [%d:0] q);" % (name, k - 1, n - 1))
    v.append("  reg [%d:0] a_r; wire [%d:0] t;" % (k - 1, n - 1))
    v.append("  always @(posedge clk) begin a_r <= a; q <= t; end")
    lo = min(k, 6)
    pad = ("%d'b0, " % (6 - lo)) if lo < 6 else ""
    v.append("  wire [5:0] ai = {%sa_r[%d:0]};" % (pad, lo - 1))
    ns = nslices(k)
    for b in range(n):
        for s in range(ns):
            v.append("  wire l%d_%d;" % (b, s))
            v.append('  (* DONT_TOUCH = "true" *) LUT6 #(.INIT(64\'h%016X)) %s_b%d_l%d '
                     '(.O(l%d_%d), .I0(ai[0]), .I1(ai[1]), .I2(ai[2]), .I3(ai[3]), .I4(ai[4]), .I5(ai[5]));'
                     % (init[(b, s)], name, b, s, b, s))
        # combine 64-entry slices into 256-entry blocks with MUXF7/F8, then fixed mux tree
        blocks = []  # signal names of block outputs
        i = 0
        while i < ns:
            grp = min(4, ns - i)
            if grp == 1:
                blocks.append("l%d_%d" % (b, i))
            elif grp == 2:
                v.append("  wire m7_%d_%d;" % (b, i))
                v.append('  (* DONT_TOUCH = "true" *) MUXF7 %s_b%d_f7_%d (.O(m7_%d_%d), .I0(l%d_%d), .I1(l%d_%d), .S(a_r[6]));'
                         % (name, b, i, b, i, b, i, b, i + 1))
                blocks.append("m7_%d_%d" % (b, i))
            else:
                v.append("  wire m7_%d_%d, m7_%d_%d, m8_%d_%d;" % (b, i, b, i + 2, b, i))
                v.append('  (* DONT_TOUCH = "true" *) MUXF7 %s_b%d_f7_%d (.O(m7_%d_%d), .I0(l%d_%d), .I1(l%d_%d), .S(a_r[6]));'
                         % (name, b, i, b, i, b, i, b, i + 1))
                v.append('  (* DONT_TOUCH = "true" *) MUXF7 %s_b%d_f7_%d (.O(m7_%d_%d), .I0(l%d_%d), .I1(l%d_%d), .S(a_r[6]));'
                         % (name, b, i + 2, b, i + 2, b, i + 2, b, i + 3))
                v.append('  (* DONT_TOUCH = "true" *) MUXF8 %s_b%d_f8_%d (.O(m8_%d_%d), .I0(m7_%d_%d), .I1(m7_%d_%d), .S(a_r[7]));'
                         % (name, b, i, b, i, b, i, b, i + 2))
                blocks.append("m8_%d_%d" % (b, i))
            i += grp
        # fixed mux tree over blocks using address bits 8..k-1
        bit = 8
        lvl = 0
        while len(blocks) > 1:
            nxt = []
            for j in range(0, len(blocks), 2):
                if j + 1 < len(blocks):
                    w = "x%d_%d_%d" % (b, lvl, j // 2)
                    v.append("  wire %s; assign %s = a_r[%d] ? %s : %s;" % (w, w, bit, blocks[j + 1], blocks[j]))
                    nxt.append(w)
                else:
                    nxt.append(blocks[j])
            blocks = nxt
            bit += 1
            lvl += 1
        v.append("  assign t[%d] = %s;" % (b, blocks[0]))
    v.append("endmodule")
    return "\n".join(v) + "\n"


def rand_table(k, n, rng):
    return [rng.getrandbits(n) for _ in range(1 << k)]


def smooth_table(k, n, rng):
    """monotone-ish saturating curve + small noise: what trained splines look like."""
    import math
    t = []
    for x in range(1 << k):
        u = (x / ((1 << k) - 1)) * 2 - 1
        y = math.tanh(3 * u) * 0.5 + 0.5
        t.append(max(0, min((1 << n) - 1, int(y * ((1 << n) - 1)))))
    return t


def hexfile(table, n):
    w = (n + 3) // 4
    return "\n".join(("%0" + str(w) + "X") % x for x in table) + "\n"


def testbench(tables, top="top"):
    """tables: list of (name, k, n). Exhaustive sweep of every address, compare vs hex reference."""
    v = ["`timescale 1ns/1ps", "module tb;", "  reg clk = 0; always #1 clk = ~clk;", "  integer errs = 0, x;"]
    for (nm, k, n) in tables:
        v.append("  reg [%d:0] a_%s = 0; wire [%d:0] q_%s; reg [%d:0] ref_%s [0:%d];"
                 % (k - 1, nm, n - 1, nm, n - 1, nm, (1 << k) - 1))
    ports = ", ".join(".a_%s(a_%s), .q_%s(q_%s)" % (nm, nm, nm, nm) for (nm, _, _) in tables)
    v.append("  %s dut (.clk(clk), %s);" % (top, ports))
    v.append("  initial begin"); v.append("    #300;")
    for (nm, k, n) in tables:
        v.append('    $readmemh("ref_%s.hex", ref_%s);' % (nm, nm))
    mx = max(1 << k for (_, k, _) in tables)
    v.append("    for (x = 0; x < %d; x = x + 1) begin" % mx)
    v.append("      @(negedge clk);")
    for (nm, k, n) in tables:
        v.append("      a_%s = x %% %d;" % (nm, 1 << k))
    v.append("      @(posedge clk); @(posedge clk); #0.5;")
    for (nm, k, n) in tables:
        v.append("      if (q_%s !== ref_%s[x %% %d]) begin errs = errs + 1; if (errs < 10) $display(\"MISMATCH %s addr=%%0d got=%%h want=%%h\", x %% %d, q_%s, ref_%s[x %% %d]); end"
                 % (nm, nm, 1 << k, nm, 1 << k, nm, nm, 1 << k))
    v.append("    end")
    v.append('    $display("SWEEP DONE: %0d addresses x %d tables, mismatches=%0d", ' + str(mx) + ", " + str(len(tables)) + ", errs);")
    v.append('    if (errs == 0) $display("RESULT: PASS"); else $display("RESULT: FAIL");')
    v.append("    $finish;")
    v.append("  end")
    v.append("endmodule")
    return "\n".join(v) + "\n"


def top_module(tables, top="top"):
    ports = ["input clk"] + ["input [%d:0] a_%s, output [%d:0] q_%s" % (k - 1, nm, n - 1, nm) for (nm, k, n) in tables]
    v = ["module %s (%s);" % (top, ", ".join(ports))]
    for (nm, k, n) in tables:
        v.append("  %s u_%s (.clk(clk), .a(a_%s), .q(q_%s));" % (nm, nm, nm, nm))
    v.append("endmodule")
    return "\n".join(v) + "\n"


def plain_module(name, k, n, table):
    """Traditional flow: contents baked into behavioural logic (case ROM); synthesis may optimise freely."""
    v = ["module %s (input clk, input [%d:0] a, output reg [%d:0] q);" % (name, k - 1, n - 1),
         "  reg [%d:0] a_r; (* rom_style = \"distributed\" *) reg [%d:0] t;" % (k - 1, n - 1),
         "  always @(posedge clk) begin a_r <= a; q <= t; end",
         "  always @* case (a_r)"]
    for x, val in enumerate(table):
        v.append("    %d'd%d: t = %d'h%X;" % (k, x, n, val))
    v.append("    default: t = 0;")
    v.append("  endcase")
    v.append("endmodule")
    return "\n".join(v) + "\n"
