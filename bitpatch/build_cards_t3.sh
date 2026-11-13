#!/bin/bash
#SBATCH -A cs2401
#SBATCH -p debug
#SBATCH -c 2
#SBATCH --mem=6G
#SBATCH --time=00:30:00
#SBATCH -x node04,node05
# builds swap_host, the t3 difference / inverted-FFFF xclbins and the card folders swap_full, swap_diff, swap_diff_viv, ffff_inv (expected_V2 added later by the sim job)
source ~/lutnn_r0/smoke/env.sh >/dev/null 2>&1; source /opt/xilinx/xrt/setup.sh >/dev/null 2>&1
B=$HOME/lutnn_r3/bitmap; cd $B; mkdir -p xcl card
g++ -std=c++17 -O2 -o swap_host hw/swap_host.cpp -I"$XILINX_XRT/include" -L"$XILINX_XRT/lib" -lxrt_coreutil -lpthread -Wl,--allow-shlib-undefined && echo "BUILD OK swap_host" || echo "BUILD FAILED"
T=$HOME/lutnn_r1/hw/kan_t3.xclbin
xclbinutil -i $T --replace-section BITSTREAM:RAW:up/t3_diffA.bit -o xcl/kan_t3_diffA.xclbin
xclbinutil -i $T --replace-section BITSTREAM:RAW:up/t3_diffA_keep.bit -o xcl/kan_t3_diffA_keep.xclbin
xclbinutil -i $T --replace-section BITSTREAM:RAW:up/t3_V2_inv.bit -o xcl/kan_t3_V2inv.xclbin
for f in $T xcl/kan_t3_diffA.xclbin xcl/kan_t3_diffA_keep.xclbin xcl/kan_t3_V2inv.xclbin $HOME/lutnn_r2/bitmap/xclbin_bp/kan_t3A_bp.xclbin; do
  echo "XCLBIN $f $(stat -c %s $f) sha256 $(sha256sum $f | cut -c1-64) uuid $(head -c 432 $f | tail -c 16 | xxd -p)"
done
for f in xcl/kan_t3_diffA.xclbin xcl/kan_t3_V2inv.xclbin; do xclbinutil -i $f --dump-section BITSTREAM:RAW:/tmp/chk_$$.bit >/dev/null 2>&1; echo "SECTION $f $(stat -c %s /tmp/chk_$$.bit) $(sha256sum /tmp/chk_$$.bit | cut -c1-16)"; done; rm -f /tmp/chk_$$.bit
