#!/bin/bash
#SBATCH -A cs2401
#SBATCH -p debug
#SBATCH -c 8
#SBATCH --mem=40G
#SBATCH --time=04:00:00
#SBATCH -x node04,node05
# Vivado reference difference bitstreams for t3 and cbt1 (and L with tag L): sequential sessions in one job
B=$HOME/lutnn_r3/bitmap
D1=$HOME/lutnn_r1/hw/_x_t3/link/vivado/vpl/prj/prj.runs/impl_1/level0_wrapper_routed.dcp
D2=$HOME/lutnn_r1/hw/_x_cbt1/link/vivado/vpl/prj/prj.runs/impl_1/level0_wrapper_routed.dcp
bash $B/hw/vivado_diffbits.sh t3 $D1 "A=$B/pt3/patch_A.txt V2=$B/pt3/patch_V2.txt"
bash $B/hw/vivado_diffbits.sh cbt1 $D2 "A=$B/pcb/patch_A.txt V2=$B/pcb/patch_V2.txt"
