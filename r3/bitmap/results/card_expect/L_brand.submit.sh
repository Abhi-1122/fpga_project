#!/bin/bash
# MAIN SESSION ONLY. Run from this folder.
FS=${FPGA_SUBMIT:-$HOME/fpga-client/fpga-client/fpga-submit}
$FS --check design.xclbin host
$FS design.xclbin host --input in.bin --input expected_Brand.bin --input expected_A.bin -- design.xclbin expected_Brand.bin expected_A.bin
