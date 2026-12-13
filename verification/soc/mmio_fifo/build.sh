#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
src=verification/soc/mmio_fifo
modes=(current)
if [[ ${1:-} == --study ]]; then
    modes=(base hold head)
elif [[ $# -ne 0 ]]; then
    echo "usage: $0 [--study]" >&2
    exit 2
fi
for mode in "${modes[@]}"; do
    dst="build/soc/mmio-study/$mode"
    python3 "$src/models.py" "$mode"
    verilator --cc --assert -Wall -Wno-UNUSED -Wno-STMTDLY -f "$dst/files.f" \
        --top-module text_node --Mdir "$dst/model"
    make -s -C "$dst/model" -f Vtext_node.mk -j"${JOBS:-2}" Vtext_node__ALL.a
done
out=build/soc/mmio-study
cc=${RISCV_CC:-riscv-none-elf-gcc}
for probe in LIVE SQUASH FORWARD REORDER RAM; do
    "$cc" -march=rv32im_zicsr -mabi=ilp32 -nostdlib \
        -Wl,--no-relax,-n,-Ttext=0x80000000,-e,_start "-D$probe" \
        "$src/probe.S" -o "$out/$probe.elf"
done
inc=${VERILATOR_ROOT:-/usr/share/verilator}/include
for mode in "${modes[@]}"; do
    dst="$out/$mode"
    g++ -std=c++14 -O2 -I"$inc" -I"$inc/vltstd" -I"$dst/model" -Isim/tb \
        "$src/fifo.cpp" sim/tb/sim_mem.cpp "$inc/verilated.cpp" \
        "$dst/model/Vtext_node__ALL.a" -o "$dst/fifo"
done
