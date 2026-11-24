#!/usr/bin/env bash
# deploy.sh <model> <lutram|lutram8|lutramsp|bram|bram2|cfglut> [P]  : generate the model dir locally (~/rtw_work/models/<model>_<impl>) and copy it to the cluster
H=$(dirname $(readlink -f $0)); M=$1; I=$2; P=${3:-1}; O=~/rtw_work/models/${M}_$I
if [ $I = lutram8 ]; then /usr/bin/python3.12 $H/gen_ram64m8.py $M $O; elif [ $I = lutram ]; then /usr/bin/python3.12 $H/gen_lutram.py $M $O $P; elif [ $I = bram ]; then BRAM=1 /usr/bin/python3.12 $H/gen_lutram.py $M $O $P; elif [ $I = bram2 ]; then BRAM=2 /usr/bin/python3.12 $H/gen_lutram.py $M $O $P; elif [ $I = lutramsp ]; then SP=1 /usr/bin/python3.12 $H/gen_lutram.py $M $O $P; else /usr/bin/python3.12 $H/gen_cfglut.py $M $O; fi || exit 1
ssh fpga "mkdir -p ~/lutnn_r3/rtw/models" && rsync -a --delete $O fpga:lutnn_r3/rtw/models/
