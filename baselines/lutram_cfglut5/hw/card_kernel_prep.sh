#!/bin/bash
#SBATCH -A cs2401
#SBATCH -p debug
#SBATCH -x node04,node05
#SBATCH -c 4
#SBATCH --mem=16G
# D6 step 1 (one job): behavioural simulation of the wrapper, package the RTL kernel, compile the host. Run in ~/lutnn_r3/rtw/hw.
source ~/lutnn_r0/smoke/env.sh
cd ~/lutnn_r3/rtw/hw
bash wrap_sim.sh                                   # -> wrap_sim.log (RESULT rtw_axis ...)
SRC=$PWD WRAP=$PWD/rtw_axis.v XO=rtw.xo vivado -mode batch -nolog -nojournal -source pack.tcl > pack.log 2>&1; echo "PACK exit $?" >> pack.log
g++ -std=c++17 -O2 -o host_rtw host_rtw.cpp -I$XILINX_XRT/include -L$XILINX_XRT/lib -lxrt_coreutil -pthread > host_build.log 2>&1; echo "HOST exit $?" >> host_build.log
ls -la rtw.xo host_rtw
