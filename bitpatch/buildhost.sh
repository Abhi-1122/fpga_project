#!/bin/bash
#SBATCH -A cs2401
#SBATCH -p debug
#SBATCH -c 2
#SBATCH --mem=4G
#SBATCH --time=00:10:00
#SBATCH -x node04,node05
# usage: sbatch buildhost.sh <src.cpp> <out binary>   (g++ command of ~/fpga-client/fpga-client/README.md; compute node only)
source /opt/xilinx/xrt/setup.sh
g++ -std=c++17 -O2 -o $2 $1 -I"$XILINX_XRT/include" -L"$XILINX_XRT/lib" -lxrt_coreutil -lpthread -Wl,--allow-shlib-undefined && echo BUILD OK $2 || echo BUILD FAILED $2
