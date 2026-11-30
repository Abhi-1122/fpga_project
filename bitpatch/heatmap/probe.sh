#!/bin/bash
#SBATCH -A cs2401
#SBATCH -p debug
#SBATCH -c 4
#SBATCH --mem=24G
#SBATCH --time=00:40:00
#SBATCH -x node04,node05
source /home/Xilinx/2025.1/Vivado/settings64.sh; export LM_LICENSE_FILE=2100@rce.iiit.ac.in
mkdir -p $HOME/hm_tmp; cd $HOME/hm_tmp
vivado -mode batch -source $HOME/hm_tmp/probe.tcl -log probe.vlog -journal probe.jou
