#!/usr/bin/env bash
# Card job: run manually through the cluster's card submission gate, from this folder (design.xclbin, host_rtw and inputs files present). Run `fpga-submit --check` with the same arguments first.
# The gate puts the inputs in inputs/; host_rtw prefixes inputs/ itself, so expected files are passed by bare name.
fpga-submit design.xclbin host_rtw --input in.bin --input wr_A.bin --input wr_B.bin --input expected_A.bin --input expected_B.bin -- design.xclbin expected_A.bin expected_B.bin
