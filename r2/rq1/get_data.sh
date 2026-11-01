#!/usr/bin/env bash
# Fetch the OpenML JSC split used by the LUT-NN literature (as shipped in the KANELE repo) into $JSC_DIR (default ~/jsc_data).
# 830,000 jets (OpenML 42468 hls4ml_lhc_jets_hlf), standardised, 664,000 train / 166,000 test.
set -e
D=${JSC_DIR:-$HOME/jsc_data}; mkdir -p $D; T=$(mktemp -d)
git clone -q --depth 1 https://github.com/duchstf/KANELE $T/k
cp $T/k/benchmarks/JSC_OpenML/data/{X_train,X_test,y_train,y_test}.npy $D/
mkdir -p $D/kanele_official && cp -r $T/k/benchmarks/JSC_OpenML/models/official/. $D/kanele_official/
cp -r $T/k/benchmarks/JSC_CERNBox/models $D/kanele_cernbox_models 2>/dev/null || true
rm -rf $T; md5sum $D/*.npy
