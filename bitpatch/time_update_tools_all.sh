#!/bin/bash
#SBATCH -A cs2401
#SBATCH -p debug
#SBATCH -c 4
#SBATCH --mem=12G
#SBATCH --time=01:30:00
#SBATCH -x node04,node05
# E5.6 timing, one job (same node, same load) for t3, cbt1 and L: bitpatch (read-back on / off) and bitdiff, each + xclbinutil, 5 runs
B=$HOME/lutnn_r3/bitmap; cd $B
export ANCH="$B/maps/t3.npz $B/maps/cbt1.npz"
PADS=$B/maps/t3.pads.json bash hw/time_update_tools.sh t3 $HOME/lutnn_r1/hw/kan_t3.xclbin work/tmpl_t3.bit maps/t3.npz pt3/patch_A.txt out_t3
PADS=$B/maps/cbt1.pads.json bash hw/time_update_tools.sh cbt1 $HOME/lutnn_r1/hw/kan_cbt1.xclbin work/tmpl_cbt1.bit maps/cbt1.npz pcb/patch_A.txt out_cbt1
PADS=$B/maps/L.pads.json bash hw/time_update_tools.sh L $B/work/kan_Lt1.xclbin work/tmpl_L.bit maps/L.npz gen/patch_A.txt out_L
