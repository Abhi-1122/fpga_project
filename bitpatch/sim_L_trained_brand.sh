#!/bin/bash
#SBATCH -A cs2401
#SBATCH -p debug
#SBATCH -c 4
#SBATCH --mem=32G
#SBATCH --time=08:00:00
#SBATCH -x node04,node05
B=$HOME/lutnn_r3/bitmap
bash $B/hw/sim_L_template.sh $B/gen/patch_T.txt $B/gen/expected_T.bin 2048 T
bash $B/hw/sim_L_template.sh - $B/gen/expected_Brand.bin 2048 Brand
