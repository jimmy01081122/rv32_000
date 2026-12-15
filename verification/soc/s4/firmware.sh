#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
out="$PWD/build/soc/s4"
python3 scripts/s1_constants.py "$out"
cc=${RISCV_CC:-riscv-none-elf-gcc}
bsp=software/soc/s3
flags=(-march=rv32im_zicsr -mabi=ilp32 -nostdlib -I"$out" -Wl,--no-relax,-n,-e,_start)
"$cc" "${flags[@]}" -Wl,-Ttext=0 software/soc/s1/boot.S -o "$out/boot.elf"
python3 software/soc/s1/image.py "$out/boot.elf" 0
"$cc" "${flags[@]}" -Os -Wall -Wextra -Werror -ffreestanding -msmall-data-limit=0 \
    -I"$bsp" -Wl,-T,"$bsp/app.ld" "$bsp/start.S" software/soc/s4/{chat,transport}.c -o "$out/chat.elf"
python3 software/soc/s1/image.py "$out/chat.elf" 0x80000000
