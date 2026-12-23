#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
out="$PWD/build/soc/pixels"
model="$out/model"
inc=${VERILATOR_ROOT:-/usr/share/verilator}/include
sim/handset/firmware.sh
mkdir -p "$out"
cp build/soc/s2/{boot.bin,counter.img,counter.bin,s1.h,s1.svh} "$out/"
verilator "-GCACHE=1'b1" --cc --assert -Wall -Wno-UNUSED -Wno-STMTDLY -I"$out" \
    -DRV32_PIXEL_TRACE -Isim/flow/pixels -f sim/scripts/rv32_ooo_core.f rtl/soc/*.sv \
    --top-module rv32_s1_soc --Mdir "$model"
make -s -C "$model" -f Vrv32_s1_soc.mk -j"${JOBS:-2}" Vrv32_s1_soc__ALL.a
g++ -std=c++14 -O2 -UNDEBUG -I"$inc" -I"$inc/vltstd" -I"$model" -I"$out" \
    sim/flow/pixels/capture.cpp "$inc/verilated.cpp" "$model/Vrv32_s1_soc__ALL.a" -o "$out/capture"
(cd "$out" && ./capture >events.log)
python3 sim/flow/pixels/extract.py
