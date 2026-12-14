#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
dst=build/soc/s2/cache-test
mkdir -p "$dst"
verilator --cc --assert -Wall -Wno-UNUSED --Mdir "$dst" rtl/soc/rv32_s2_cache.sv \
    --exe "$PWD/verification/soc/s2/cache.cpp" -CFLAGS "-UNDEBUG" -o test
make -s -C "$dst" -f Vrv32_s2_cache.mk -j"${JOBS:-2}"
"$dst/test"
