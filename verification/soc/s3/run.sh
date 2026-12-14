#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
out="$PWD/build/soc/s3"
src="$PWD/verification/soc/s3"
bsp="$PWD/software/soc/s3"
inc=${VERILATOR_ROOT:-/usr/share/verilator}/include
cc=${RISCV_CC:-riscv-none-elf-gcc}
python3 scripts/s1_constants.py "$out"
args=(-march=rv32im_zicsr -mabi=ilp32 -nostdlib -I"$out" -Wl,--no-relax,-n,-e,_start)
"$cc" "${args[@]}" -Wl,-Ttext=0 software/soc/s1/boot.S -o "$out/boot.elf"
python3 software/soc/s1/image.py "$out/boot.elf" 0
for name in probe scan; do
    "$cc" "${args[@]}" -Os -Wall -Wextra -Werror -ffreestanding -msmall-data-limit=0 \
        -I"$bsp" "-D${name^^}" -Wl,-T,"$bsp/app.ld" "$bsp/start.S" "$src"/probe.{S,c} -o "$out/$name.elf"
    python3 software/soc/s1/image.py "$out/$name.elf" 0x80000000
done
for cache in 0 1; do
    model="$out/model$cache"
    verilator "-GCACHE=1'b$cache" --cc --assert -Wall -Wno-UNUSED -Wno-STMTDLY -I"$out" \
        -f sim/scripts/rv32_ooo_core.f rtl/soc/*.sv --top-module rv32_s1_soc --Mdir "$model"
    make -s -C "$model" -f Vrv32_s1_soc.mk -j"${JOBS:-2}" Vrv32_s1_soc__ALL.a
    g++ -std=c++14 -O2 -I"$inc" -I"$inc/vltstd" -I"$model" -I"$out" \
        "$src/system.cpp" "$inc/verilated.cpp" "$model/Vrv32_s1_soc__ALL.a" -o "$model/run"
    echo "CACHE=$cache"
    (cd "$out" && "$model/run" probe)
done
(cd "$out" && model1/run scan)
