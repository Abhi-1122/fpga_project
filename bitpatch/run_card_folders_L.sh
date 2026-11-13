#!/bin/bash
#SBATCH -A cs2401
#SBATCH -p debug
#SBATCH -c 2
#SBATCH --mem=4G
#SBATCH --time=00:20:00
#SBATCH -x node04,node05
bash $HOME/lutnn_r3/bitmap/hw/mk_card_folders_L.sh > $HOME/lutnn_r3/bitmap/work/mkfolders_L.log 2>&1
