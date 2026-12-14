#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
sim/handset/firmware.sh
out="$PWD/build/soc/s2"
cache=${CACHE:-0}
suffix=""
if [[ "$cache" == 1 ]]; then suffix="-cache"; fi
model="$out/rom$suffix"
verilator "-GCACHE=1'b$cache" --cc --assert -Wall -Wno-UNUSED -Wno-STMTDLY -I"$out" \
    -f sim/scripts/rv32_ooo_core.f rtl/soc/*.sv --top-module rv32_s1_soc --Mdir "$model"
make -s -C "$model" -f Vrv32_s1_soc.mk -j"${JOBS:-2}" Vrv32_s1_soc__ALL.a
inc=${VERILATOR_ROOT:-/usr/share/verilator}/include
g++ -std=c++14 -O2 -I"$inc" -I"$inc/vltstd" -I"$model" -I"$out" \
    sim/handset/scan.cpp "$inc/verilated.cpp" "$model/Vrv32_s1_soc__ALL.a" -o "$out/scan$suffix"
