#!/bin/bash
# usage: run_dwn.sh <data tag: r2|cernbox>   DWN JSC sm (1x10, 1x50), md (1x360); tau = 1/<Table 14 value> divided in GroupSum: arg tau is the divisor
D=$1; H=$(dirname $(readlink -f $0)); cd /tmp
for c in "dwn_sm10_$D layers=10 tau=1.428571" "dwn_sm50_$D layers=50 tau=3.333333" "dwn_md360_$D layers=360 tau=10"; do
  set -- $c; n=$1; shift
  /usr/bin/python3.12 -P $H/dwn.py $n "$@" data=$D > $H/logs/train/$n.log 2>&1
done
