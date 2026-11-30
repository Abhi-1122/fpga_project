#!/usr/bin/env bash
# fetch.sh [results|results_clk1] : copy the small result files from the cluster and add each model's meta.json
B=${1:-results}; H=$(dirname $(readlink -f $0))
rsync -a --exclude='*.dcp' fpga:lutnn_r3/strmatch/$B/ $H/$B/
for d in $H/$B/*_P*/; do n=$(basename $d); rsync -a fpga:lutnn_r3/strmatch/models/$n/meta.json $d/; done
