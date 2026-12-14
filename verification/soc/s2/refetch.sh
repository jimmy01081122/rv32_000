#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
out="$PWD/build/soc/s2"
src="$PWD/verification/soc/s2"
model="$out/rom-cache"
inc=${VERILATOR_ROOT:-/usr/share/verilator}/include
cc=${RISCV_CC:-riscv-none-elf-gcc}
"$cc" -march=rv32im_zicsr_zifencei -mabi=ilp32 -nostdlib -I"$out" \
    -Wl,--no-relax,-n,-Ttext=0x80000000,-e,_start "$src/refetch.S" -o "$out/refetch.elf"
python3 software/soc/s1/image.py "$out/refetch.elf" 0x80000000
g++ -std=c++14 -O2 -I"$inc" -I"$inc/vltstd" -I"$model" -I"$out" \
    "$src/refetch.cpp" "$inc/verilated.cpp" "$model/Vrv32_s1_soc__ALL.a" -o "$out/refetch"
cd "$out"
./refetch
