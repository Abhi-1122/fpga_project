#!/bin/bash
#SBATCH -A cs2401
#SBATCH -p debug
#SBATCH -c 4
#SBATCH --mem=12G
#SBATCH --time=00:40:00
#SBATCH -x node04,node05
# usage: sbatch time_update_tools.sh <tag> <template.xclbin> <template.bit> <map.npz> <patch.txt> <outprefix>
# median of 5 consecutive runs of bitpatch.py (read-back check on, then --no-verify) + xclbinutil --replace-section, and of bitdiff.py + xclbinutil; python3 = cluster python 3.6
source ~/lutnn_r0/smoke/env.sh >/dev/null 2>&1
B=$HOME/lutnn_r3/bitmap; cd $B; TAG=$1; XCL=$2; TB=$3; MAP=$4; PF=$5; OUT=$6; mkdir -p $OUT
LOG=$B/bpt_$TAG.log; echo "NODE $(hostname) $(uptime) $(python3 --version 2>&1)" > $LOG
for mode in verify noverify diff; do
  for i in 1 2 3 4 5; do
    s=$(date +%s.%N)
    case $mode in
      verify)   python3 code/bitpatch.py $TB $MAP $PF -o $OUT/p_$mode.bit > $OUT/p_$mode.log 2>&1 || echo FAILED >> $LOG ;;
      noverify) python3 code/bitpatch.py --no-verify $TB $MAP $PF -o $OUT/p_$mode.bit > $OUT/p_$mode.log 2>&1 || echo FAILED >> $LOG ;;
      diff)     python3 code/bitdiff.py $TB $MAP $PF -o $OUT/p_$mode.bit ${PADS:+--pads $PADS} ${ANCH:+--anchors $ANCH} > $OUT/p_$mode.log 2>&1 || echo FAILED >> $LOG ;;
    esac
    m=$(date +%s.%N)
    xclbinutil -i $XCL --replace-section BITSTREAM:RAW:$OUT/p_$mode.bit -o $OUT/p_$mode.xclbin > $OUT/x_$mode.log 2>&1
    e=$(date +%s.%N)
    echo "$TAG $mode run $i patch_s $(echo "$m - $s" | bc) xclbinutil_s $(echo "$e - $m" | bc) total_s $(echo "$e - $s" | bc)" >> $LOG
  done
done
sha256sum $OUT/p_verify.bit $OUT/p_noverify.bit $OUT/p_diff.bit >> $LOG; ls -l $OUT/p_*.bit $OUT/p_*.xclbin >> $LOG
