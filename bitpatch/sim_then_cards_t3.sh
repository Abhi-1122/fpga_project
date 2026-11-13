#!/bin/bash
#SBATCH -A cs2401
#SBATCH -p debug
#SBATCH -c 4
#SBATCH --mem=32G
#SBATCH --time=06:00:00
#SBATCH -x node04,node05
# sequential: t3 V2 expected output (RTL sim), L Brand RTL-vs-golden sim (65,536 vectors), then the t3 card folders
B=$HOME/lutnn_r3/bitmap
bash $B/hw/sim_t3.sh $B/up/patch_V2_t3.txt V2
bash $B/hw/sim.sh $B/gen/rtl $B/gen/expected_Brand.bin 65536 Lbrand
bash $B/hw/build_swap_host.sh > $B/work/build_swap.log 2>&1
bash $B/hw/mk_card_folders.sh > $B/work/mkfolders.log 2>&1
