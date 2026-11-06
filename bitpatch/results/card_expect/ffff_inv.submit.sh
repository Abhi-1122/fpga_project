#!/bin/bash
# Card job: run manually through the course gate, from this folder.
FS=${FPGA_SUBMIT:-$HOME/fpga-client/fpga-client/fpga-submit}
$FS --check design.xclbin host
$FS design.xclbin host --input in.bin --input expected_V2.bin --input expected_Brand.bin -- design.xclbin expected_V2.bin expected_Brand.bin
