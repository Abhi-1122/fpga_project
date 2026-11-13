# Smoke test for the RCE toolchain: HLS kernel, v++ link and XRT host.
SHELL := /bin/bash
ENV   := source $(CURDIR)/env.sh >/dev/null;
HLS   := build/hls
XO    := $(HLS)/dloop.xo
.PHONY: csim csynth cosim hw hw_emu host run_emu
csim:
	$(ENV) vitis-run --mode hls --csim --config hls_config.cfg --work_dir $(HLS)
csynth: $(XO)
$(XO): src/kernel.cpp hls_config.cfg
	$(ENV) v++ -c --mode hls --config hls_config.cfg --work_dir $(HLS)
cosim: $(XO)
	$(ENV) vitis-run --mode hls --cosim --config hls_config.cfg --work_dir $(HLS)
hw:     build/hw/dloop.xclbin
hw_emu: build/hw_emu/dloop.xclbin
build/%/dloop.xclbin: $(XO)
	mkdir -p build/$*
	$(ENV) cd build/$* && v++ -l -t $* --platform $$PLATFORM $(CURDIR)/$(XO) -o dloop.xclbin
host: build/host
build/host: src/host.cpp
	$(ENV) g++ -std=c++17 -O2 -o $@ $< -I$$XILINX_XRT/include -L$$XILINX_XRT/lib -lxrt_coreutil -pthread
run_emu: build/host build/hw_emu/dloop.xclbin
	$(ENV) cd build/hw_emu && emconfigutil --platform $$PLATFORM --od . >/dev/null && XCL_EMULATION_MODE=hw_emu ../host dloop.xclbin
