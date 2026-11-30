#!/bin/bash
#SBATCH -A cs2401
#SBATCH -p debug
#SBATCH -c 2
#SBATCH --mem=8G
#SBATCH --time=00:20:00
#SBATCH -x node04,node05
source /home/Xilinx/2025.1/Vivado/settings64.sh; export LM_LICENSE_FILE=2100@rce.iiit.ac.in
mkdir -p $HOME/hm_tmp; cd $HOME/hm_tmp
vivado -mode batch -source $HOME/hm_tmp/geom.tcl -log geom.vlog -journal geom.jou
