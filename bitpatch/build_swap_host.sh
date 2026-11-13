#!/bin/bash
#SBATCH -A cs2401
#SBATCH -p debug
#SBATCH -c 2
#SBATCH --mem=4G
#SBATCH --time=00:10:00
#SBATCH -x node04,node05
source /opt/xilinx/xrt/setup.sh >/dev/null 2>&1
cd $HOME/lutnn_r3/bitmap
g++ -std=c++17 -O2 -o swap_host hw/swap_host.cpp -I"$XILINX_XRT/include" -L"$XILINX_XRT/lib" -lxrt_coreutil -lpthread -Wl,--allow-shlib-undefined && echo "BUILD OK swap_host" || echo "BUILD FAILED"
ldd swap_host | grep -i "not found"; ldd -v swap_host 2>/dev/null | grep -E "GLIBC_2\.[0-9]+|GLIBCXX_3[^ ]*" -o | sort -uV | tail -3; ls -l swap_host
