#!/usr/bin/env bash
# Run on the login node: csim+csynth+cosim on a compute node (srun), then hw build as a batch job.
set -euo pipefail
cd "$(dirname "$0")"
cp -n ~/MiniProject_FPGA/mini1-gemm-final-starter/mini1-gemm/env.sh . 2>/dev/null || true
mkdir -p build/logs
srun -A cs2401 -p debug -c 8 --mem=16G --time=00:45:00 \
  bash -c 'hostname; /usr/bin/time -f "csim %e s" make csim && /usr/bin/time -f "csynth %e s" make csynth && /usr/bin/time -f "cosim %e s" make cosim' \
  2>&1 | tee build/logs/front.log
sbatch -A cs2401 -p debug -c 8 --mem=32G --time=03:00:00 --job-name=smoke-hw \
  --output=build/logs/hw-%j.log --wrap='hostname; /usr/bin/time -f "hw %e s" make hw'
