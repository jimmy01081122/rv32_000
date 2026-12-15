#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
out="$PWD/build/soc/s4"
python3 scripts/s1_constants.py "$out"
model="$out/model"
verilator "-GCACHE=1'b1" --cc --assert -Wall -Wno-UNUSED -Wno-STMTDLY -I"$out" \
    -f sim/scripts/rv32_ooo_core.f rtl/soc/*.sv --top-module rv32_s1_soc --Mdir "$model"
make -s -C "$model" -f Vrv32_s1_soc.mk -j"${JOBS:-2}" Vrv32_s1_soc__ALL.a
