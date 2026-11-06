#!/bin/bash
# Card job: run manually through the course gate, from this folder.  Step 1 is the pre-check (no card use).
FS=${FPGA_SUBMIT:-$HOME/fpga-client/fpga-client/fpga-submit}
$FS --check design.xclbin swap_host
$FS design.xclbin swap_host --input in.bin --input expected_Brand.bin --input expected_A.bin --input next.xclbin -- design.xclbin next.xclbin expected_Brand.bin expected_A.bin
