#!/bin/bash
#SBATCH -A cs2401
#SBATCH -p debug
#SBATCH -c 4
#SBATCH --mem=8G
#SBATCH --time=00:30:00
#SBATCH -x node04,node05
# bitpatch timing, median of 5, WITH the read-back check (default) and WITHOUT (--no-verify); patch + xclbinutil.
# builds the bitpatch xclbins for t3 -> A and cbt1 -> A (with the check on).
source ~/lutnn_r0/smoke/env.sh >/dev/null 2>&1
B=$HOME/lutnn_r2/bitmap; mkdir -p $B/xclbin_bp; cd $B
echo "NODE $(hostname) $(uptime) $(python3 --version 2>&1)" > bp_time.log
for tag in t3 cbt1; do
  for mode in verify noverify; do
    flag=""; [ $mode = noverify ] && flag="--no-verify"
    for i in 1 2 3 4 5; do
      s=$(date +%s.%N)
      python3 bp/bitpatch.py $flag work/tmpl_$tag.bit maps/$tag.npz patches_$tag/patch_A.txt -o xclbin_bp/bp_${tag}A_$mode.bit > xclbin_bp/bp_${tag}A_$mode.log 2>&1 || echo "FAILED $tag $mode $i" >> bp_time.log
      m=$(date +%s.%N)
      xclbinutil -i $HOME/lutnn_r1/hw/kan_$tag.xclbin --replace-section BITSTREAM:RAW:xclbin_bp/bp_${tag}A_$mode.bit -o xclbin_bp/kan_${tag}A_bp_$mode.xclbin > xclbin_bp/xclbinutil_${tag}A_$mode.log 2>&1
      e=$(date +%s.%N)
      echo "$tag $mode run $i patch_s $(echo "$m - $s" | bc) xclbinutil_s $(echo "$e - $m" | bc) total_s $(echo "$e - $s" | bc)" >> bp_time.log
    done
  done
  cmp xclbin_bp/bp_${tag}A_verify.bit xclbin_bp/bp_${tag}A_noverify.bit && echo "$tag verify and noverify outputs identical" >> bp_time.log
  cmp xclbin_bp/kan_${tag}A_bp_verify.xclbin xclbin_bp/kan_${tag}A_bp_noverify.xclbin && echo "$tag xclbins identical" >> bp_time.log
  cp xclbin_bp/bp_${tag}A_verify.bit xclbin_bp/bp_${tag}A.bit
  cp xclbin_bp/kan_${tag}A_bp_verify.xclbin xclbin_bp/kan_${tag}A_bp.xclbin
  sha256sum xclbin_bp/kan_${tag}A_bp.xclbin xclbin_bp/bp_${tag}A.bit >> bp_time.log
done
