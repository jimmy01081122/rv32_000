#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
out="$PWD/build/soc/s3"
python3 scripts/s1_constants.py "$out"
verilator --cc --assert -Wall -Wno-UNUSED -I"$out" --Mdir "$out/unit" \
    rtl/soc/rv32_s3_irq.sv --exe "$PWD/verification/soc/s3/unit.cpp" -CFLAGS "-I$out -UNDEBUG" -o run
make -s -C "$out/unit" -f Vrv32_s3_irq.mk -j"${JOBS:-2}"
"$out/unit/run"
