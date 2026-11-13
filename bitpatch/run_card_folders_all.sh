#!/bin/bash
#SBATCH -A cs2401
#SBATCH -p debug
#SBATCH -c 2
#SBATCH --mem=6G
#SBATCH --time=00:30:00
#SBATCH -x node04,node05
B=$HOME/lutnn_r3/bitmap
bash $B/hw/build_swap_host.sh > $B/work/build_swap.log 2>&1
bash $B/hw/mk_card_folders.sh > $B/work/mkfolders.log 2>&1
bash $B/hw/mk_card_folders_L.sh > $B/work/mkfolders_L.log 2>&1
