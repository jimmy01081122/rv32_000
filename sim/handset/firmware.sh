#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
out=build/soc/s2
python3 scripts/s1_constants.py "$out"
cc=${RISCV_CC:-riscv-none-elf-gcc}
args=(-march=rv32im_zicsr -mabi=ilp32 -nostdlib -I"$out" -Wl,--no-relax,-n,-e,_start)
"$cc" "${args[@]}" -Os -Wall -Wextra -Werror -ffreestanding -fno-strict-aliasing -msmall-data-limit=0 \
    -Wl,-T,software/soc/s2/handset.ld software/soc/s2/{start.S,counter.c} -o "$out/counter.elf"
"$cc" "${args[@]}" -Wl,-Ttext=0 software/soc/s1/boot.S -o "$out/boot.elf"
python3 software/soc/s1/image.py "$out/counter.elf" 0x80000000
python3 software/soc/s1/image.py "$out/boot.elf" 0
