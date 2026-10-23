#!/bin/bash
source ~/lutnn_r0/smoke/env.sh
cd ~/lutnn_r0/hw
export TMPL=$HOME/lutnn_r0/kan/gen_openml/tmpl_Brand
vivado -mode batch -source pack.tcl -log pack.log -journal pack.jou
