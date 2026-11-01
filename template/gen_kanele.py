#!/usr/bin/env python3
"""Turn a KANELÉ firmware dir into (a) a content-independent template and (b) model variants A/B.

usage: gen_kanele.py <firmware_dir> <outdir> [seed]
 outdir/orig/   original KANELÉ RTL + flat top (traditional flow, xpm ROMs)  + memA/ memBrand/ memBpert/
 outdir/tmpl/   template RTL: one TBL_<l>_<i>_<j> entity per edge (LUT6/MUXF7/MUXF8, DONT_TOUCH) + flat top
 outdir/patch_{A,Brand,Bpert}.txt   "<leaf cell name> 64'h<INIT>" lines
 outdir/tb.v    random-stream testbench (writes dout every cycle to +OUT=file)
"""
import os, re, sys, glob, shutil, random

fw, out = sys.argv[1], sys.argv[2]
seed = int(sys.argv[3]) if len(sys.argv) > 3 else 7
rng = random.Random(seed)
os.makedirs(out, exist_ok=True)

pkgl = open(f"{fw}/src/PkgLUT.vhd").read()
pkgk = open(f"{fw}/src/PkgKAN.vhd").read()
layers = {}
for m in re.finditer(r"-- Layer (\d+)", pkgl):
    L = int(m.group(1))
    g = lambda nm: int(re.search(r"constant %s_%d\s*:\s*integer\s*:=\s*(\d+)" % (nm, L), pkgl).group(1))
    signed = re.search(r"subtype\s+lut_input_t_%d\s+is\s+(\w+)" % L, pkgl).group(1) == "signed"
    layers[L] = dict(k=g("LUT_ADDR_WIDTH"), n=g("LUT_DATA_WIDTH"), signed=signed)
NI = int(re.search(r"N_INPUT\s*:\s*positive\s*:=\s*(\d+)", pkgk).group(1))
NO = int(re.search(r"N_OUTPUT\s*:\s*positive\s*:=\s*(\d+)", pkgk).group(1))
IW = int(re.search(r"INPUT_WIDTH\s*:\s*positive\s*:=\s*(\d+)", pkgk).group(1))
OW = int(re.search(r"OUTPUT_WIDTH\s*:\s*positive\s*:=\s*(\d+)", pkgk).group(1))
print("layers", layers, "NI", NI, "NO", NO, "IW", IW, "OW", OW)


def read_mem(path, k, n):
    vals = [int(x, 16) & ((1 << n) - 1) for x in open(path).read().split()]
    assert len(vals) == 1 << k, (path, len(vals))
    return vals


tables = {}  # (L,i,j) -> list
for p in sorted(glob.glob(f"{fw}/mem/lut_*.mem")):
    L, i, j = map(int, re.match(r"lut_(\d+)_(\d+)_(\d+)\.mem", os.path.basename(p)).groups())
    tables[(L, i, j)] = read_mem(p, layers[L]["k"], layers[L]["n"])
print(len(tables), "tables")


def sgn(v, n): return v - (1 << n) if v >> (n - 1) else v


def variant(kind):
    r = random.Random(seed * 1000 + {"rand": 1, "pert": 2, "rand2": 3}[kind])
    res = {}
    for key, t in tables.items():
        n = layers[key[0]]["n"]
        if kind in ("rand", "rand2"):
            res[key] = [r.getrandbits(n) for _ in t]
        else:  # perturbed: ~10% of entries move by +-1..3 (saturating) -> mimics a small fine-tune
            lo, hi = -(1 << (n - 1)), (1 << (n - 1)) - 1
            u = []
            for v in t:
                if r.random() < 0.10:
                    v = max(lo, min(hi, sgn(v, n) + r.choice([-3, -2, -1, 1, 2, 3]))) & ((1 << n) - 1)
                u.append(v)
            res[key] = u
    return res


variants = {"A": tables, "Brand": variant("rand"), "Bpert": variant("pert"), "Brand2": variant("rand2")}

# ---- mem dirs for the traditional flow / golden sim
os.makedirs(f"{out}/orig", exist_ok=True)
for tag, T in variants.items():
    d = f"{out}/orig/mem{tag}"
    os.makedirs(d, exist_ok=True)
    for (L, i, j), t in T.items():
        w = (layers[L]["n"] + 3) // 4
        open(f"{d}/lut_{L}_{i}_{j}.mem", "w").write("\n".join(("%0" + str(w) + "X") % x for x in t) + "\n")
for f in ("PkgKAN.vhd", "PkgLUT.vhd", "LUT_0.vhd", "LUT_1.vhd", "KAN.vhd"):
    if os.path.exists(f"{fw}/src/{f}"):
        shutil.copy(f"{fw}/src/{f}", f"{out}/orig/{f}")

# ---- flat top (same for both flows)
top = f"""library ieee; use ieee.std_logic_1164.all; use ieee.numeric_std.all; use work.PkgKAN.all;
entity top is port (clk : in std_logic;
  din_flat : in std_logic_vector({NI*IW-1} downto 0); dout_flat : out std_logic_vector({NO*OW-1} downto 0)); end entity;
architecture rtl of top is signal inp : input_vec_t; signal outp : output_vec_t; begin
  gi : for i in 0 to {NI-1} generate inp(i) <= unsigned(din_flat(i*{IW}+{IW-1} downto i*{IW})); end generate;
  go : for i in 0 to {NO-1} generate dout_flat(i*{OW}+{OW-1} downto i*{OW}) <= std_logic_vector(outp(i)); end generate;
  kan_inst : entity work.KAN port map (clk => clk, en => '1', input => inp, output => outp);
end architecture;
"""
open(f"{out}/orig/top.vhd", "w").write(top)

# ---- template RTL
os.makedirs(f"{out}/tmpl", exist_ok=True)
for f in ("PkgKAN.vhd", "PkgLUT.vhd"):
    shutil.copy(f"{fw}/src/{f}", f"{out}/tmpl/{f}")
open(f"{out}/tmpl/top.vhd", "w").write(top)


def phys(L, t):
    """physical address -> content. signed layers: KANELÉ uses idx = d + 2^(k-1) (flip MSB)."""
    k = layers[L]["k"]
    if layers[L]["signed"]:
        return [t[p ^ (1 << (k - 1))] for p in range(1 << k)]
    return t


def init_map(L, i, j, t):
    k, n = layers[L]["k"], layers[L]["n"]
    pt = phys(L, t)
    ns = 1 if k <= 6 else 1 << (k - 6)
    r = {}
    for b in range(n):
        for s in range(ns):
            v = 0
            for x in range(64):
                idx = (x % (1 << k)) if k < 6 else ((s << 6) | x)
                v |= ((pt[idx] >> b) & 1) << x
            r["t_%d_%d_%d_b%d_l%d" % (L, i, j, b, s)] = v
    return r


ents = []
for (L, i, j), t in sorted(tables.items()):
    k, n = layers[L]["k"], layers[L]["n"]
    assert k <= 8
    nm = "TBL_%d_%d_%d" % (L, i, j)
    im = init_map(L, i, j, t)
    ns = 1 if k <= 6 else 1 << (k - 6)
    intype = "signed" if layers[L]["signed"] else "unsigned"
    e = ["library ieee; use ieee.std_logic_1164.all; use ieee.numeric_std.all;",
         "library unisim; use unisim.vcomponents.all; use work.PkgLUT.all;",
         f"entity {nm} is port (clk : in std_logic; d : in lut_input_t_{L}; q : out lut_output_t_{L}); end entity;",
         f"architecture rtl of {nm} is",
         "  attribute DONT_TOUCH : string;",
         f"  signal a : std_logic_vector({k-1} downto 0); signal t : std_logic_vector({n-1} downto 0);"]
    sigs, body, attrs = [], [], []
    for b in range(n):
        for s in range(ns):
            sigs.append(f"  signal l{b}_{s} : std_logic;")
            lab = "t_%d_%d_%d_b%d_l%d" % (L, i, j, b, s)
            pa = ", ".join(f"I{p} => a({p})" for p in range(6) if p < k) + ("" if k >= 6 else ", " + ", ".join(f"I{p} => '0'" for p in range(k, 6)))
            body.append(f"  {lab} : LUT6 generic map (INIT => X\"{im[lab]:016X}\") port map (O => l{b}_{s}, {pa});")
            attrs.append(f"  attribute DONT_TOUCH of {lab} : label is \"true\";")
        if k <= 6:
            body.append(f"  t({b}) <= l{b}_0;")
        elif k == 7:
            sigs.append(f"  signal m{b} : std_logic;")
            lab = f"f7_{L}_{i}_{j}_b{b}"
            body.append(f"  {lab} : MUXF7 port map (O => t({b}), I0 => l{b}_0, I1 => l{b}_1, S => a(6));")
            attrs.append(f"  attribute DONT_TOUCH of {lab} : label is \"true\";")
        else:
            sigs.append(f"  signal m{b}_0, m{b}_1 : std_logic;")
            for h in (0, 1):
                lab = f"f7_{L}_{i}_{j}_b{b}_{h}"
                body.append(f"  {lab} : MUXF7 port map (O => m{b}_{h}, I0 => l{b}_{2*h}, I1 => l{b}_{2*h+1}, S => a(6));")
                attrs.append(f"  attribute DONT_TOUCH of {lab} : label is \"true\";")
            lab = f"f8_{L}_{i}_{j}_b{b}"
            body.append(f"  {lab} : MUXF8 port map (O => t({b}), I0 => m{b}_0, I1 => m{b}_1, S => a(7));")
            attrs.append(f"  attribute DONT_TOUCH of {lab} : label is \"true\";")
    e += sigs + attrs + ["begin", "  a <= std_logic_vector(d);"] + body
    e += ["  process(clk) begin if rising_edge(clk) then q <= signed(t); end if; end process;", "end architecture;"]
    ents.append("\n".join(e) + "\n")
open(f"{out}/tmpl/tables.vhd", "w").write("\n".join(ents))
kan = open(f"{fw}/src/KAN.vhd").read()
kan2, cnt = re.subn(r'entity work\.LUT_(\d+) generic map \(MEMFILE=>"lut_(\d+)_(\d+)_(\d+)\.mem"\)',
                    lambda m: "entity work.TBL_%s_%s_%s" % (m.group(2), m.group(3), m.group(4)), kan)
assert cnt == len(tables), (cnt, len(tables))
open(f"{out}/tmpl/KAN.vhd", "w").write(kan2)

for tag, T in variants.items():
    with open(f"{out}/patch_{tag}.txt", "w") as f:
        for (L, i, j), t in sorted(T.items()):
            for nme, v in sorted(init_map(L, i, j, t).items()):
                f.write("%s 64'h%016X\n" % (nme, v))

tb = f"""`timescale 1ns/1ps
module tb;
  reg clk = 0; always #0.5 clk = ~clk;
  reg [{NI*IW-1}:0] din = 0; wire [{NO*OW-1}:0] dout;
  top dut (.clk(clk), .din_flat(din), .dout_flat(dout));
  integer i, k, fd, seed = 12345, nv = 20000; reg [1023:0] fn;
  initial begin
    if (!$value$plusargs("OUT=%s", fn)) fn = "out.log";
    fd = $fopen(fn, "w");
    #300;
    for (i = 0; i < nv + 40; i = i + 1) begin
      @(negedge clk);
      $fdisplay(fd, "%h", dout);
      for (k = 0; k < {NI*IW}; k = k + 32) din[k +: 32] = $random(seed);
    end
    $fclose(fd); $display("TB DONE"); $finish;
  end
endmodule
"""
open(f"{out}/tb.v", "w").write(tb)
tot = sum(layers[L]["n"] * (1 if layers[L]["k"] <= 6 else 1 << (layers[L]["k"] - 6)) for (L, _, _) in tables)
print("template LUT6 cells:", tot, "patch lines:", sum(1 for _ in open(f"{out}/patch_A.txt")))
