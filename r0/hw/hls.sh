#!/bin/bash
source ~/lutnn_r0/smoke/env.sh
cd ~/lutnn_r0/hw
v++ -c --mode hls --config hls_$1.cfg --work_dir build/hls_$1 > hls_$1.log 2>&1
echo done $? >> hls_$1.log
