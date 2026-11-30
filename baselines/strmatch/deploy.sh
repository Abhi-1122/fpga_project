#!/usr/bin/env bash
# deploy.sh <variant> <P> [V]  : generate the model dir locally (~/strmatch_work/models/<variant>_P<P>) and copy it, with the flow scripts, to the cluster (~/lutnn_r3/strmatch)
H=$(dirname $(readlink -f $0)); N=$1_P$2; O=~/strmatch_work/models/$N
/usr/bin/python3.12 $H/gen_strmatch.py $1 $2 $O $3 || exit 1
ssh fpga "mkdir -p ~/lutnn_r3/strmatch/models" && rsync -a --delete $O fpga:lutnn_r3/strmatch/models/ && rsync -a $H/*.tcl $H/xsim.sh $H/build_and_sim.sh fpga:lutnn_r3/strmatch/
