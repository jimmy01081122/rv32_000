#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
out="$PWD/build/soc/s1"
src="$PWD/verification/soc/s1"
python3 scripts/s1_constants.py "$out"
cc=${RISCV_CC:-riscv-none-elf-gcc}
firmware() {
    "$cc" -march=rv32im_zicsr -mabi=ilp32 -nostdlib -I"$out" \
        -Wl,--no-relax,-n,-Ttext="$2",-e,_start \
        "software/soc/s1/$1.S" -o "$out/$1.elf"
    python3 software/soc/s1/image.py "$out/$1.elf" "$2"
}
firmware hello 0x80000000
firmware keys 0x80000000
firmware boot 0
build() {
    local model="$out/$1"
    verilator --cc --assert -Wall -Wno-UNUSED -Wno-STMTDLY -I"$out" \
        -f sim/scripts/rv32_ooo_core.f rtl/soc/*.sv --top-module rv32_s1_soc \
        "-GROM_BOOT=1'b$2" --Mdir "$model"
    make -s -C "$model" -f Vrv32_s1_soc.mk -j"${JOBS:-2}" Vrv32_s1_soc__ALL.a
    local inc=${VERILATOR_ROOT:-/usr/share/verilator}/include
    g++ -std=c++14 -O2 -I"$inc" -I"$inc/vltstd" -I"$model" -I"$out" \
        "$src/system.cpp" "$inc/verilated.cpp" "$model/Vrv32_s1_soc__ALL.a" -o "$model/run"
}
build direct 0
(cd "$out" && direct/run direct)
build rom 1
cd "$out"
for mode in normal magic truncated range entry outside flip trap keys; do
    rom/run "$mode"
done
