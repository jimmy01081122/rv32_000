#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
out="$PWD/build/soc/flow"
model="$out/model"
inc=${VERILATOR_ROOT:-/usr/share/verilator}/include
cc=${RISCV_CC:-riscv-none-elf-gcc}
verification/soc/s4/firmware.sh
sha256sum -c verification/soc/s4/SHA256SUMS
mkdir -p "$out"
cp build/soc/s4/{s1.h,s1.svh,boot.bin,chat.img} "$out/"
"$cc" -g -march=rv32im_zicsr -mabi=ilp32 -nostdlib -I"$out" -Wl,--no-relax,-n,-e,_start \
    -Os -ffreestanding -msmall-data-limit=0 -Isoftware/soc/s3 -Wl,-T,software/soc/s3/app.ld \
    software/soc/s3/start.S software/soc/s4/{chat,transport}.c -o "$out/symbols.elf"
python3 software/soc/s1/image.py "$out/symbols.elf" 0x80000000
cmp "$out/chat.img" "$out/symbols.img"
readelf --debug-dump=decodedline --wide "$out/symbols.elf" > "$out/code.txt"
"${RISCV_NM:-${cc%gcc}nm}" -n -S "$out/symbols.elf" > "$out/nm.txt"
verilator "-GCACHE=1'b1" --cc --assert -Wall -Wno-UNUSED -Wno-STMTDLY -I"$out" \
    -DRV32_FLOW_TRACE -Isim/flow -f sim/scripts/rv32_ooo_core.f rtl/soc/*.sv \
    --top-module rv32_s1_soc --Mdir "$model"
make -s -C "$model" -f Vrv32_s1_soc.mk -j"${JOBS:-2}" Vrv32_s1_soc__ALL.a
g++ -std=c++14 -O2 -UNDEBUG -I"$inc" -I"$inc/vltstd" -I"$model" -I"$out" \
    verification/soc/s4/pair.cpp "$inc/verilated.cpp" "$model/Vrv32_s1_soc__ALL.a" -o "$out/pair"
