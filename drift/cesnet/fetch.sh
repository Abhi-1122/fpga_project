#!/bin/bash
#SBATCH -A cs2401
#SBATCH -p debug
#SBATCH -x node04,node05
#SBATCH -t 04:00:00
#SBATCH -J q22fetch
#SBATCH -o /home/%u/cesnet_q22/fetch_%j.log
# usage on the cluster: cd ~/cesnet_q22 && sbatch fetch.sh [--dataset quic22|tlsy22] YYYYMMDD ...     (fetch.py in the same directory; one job per day or per few days, output stays in ~/cesnet_q22)
cd ~/cesnet_q22 && python3 fetch.py ~/cesnet_q22 "$@"
