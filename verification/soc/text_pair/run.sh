#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
out=build/soc/text-pair
model=$out/model
src=verification/soc/text_pair
mkdir -p "$model" "$out/bridge"
verilator --cc --assert -Wall --Mdir "$out/bridge" rtl/soc/rv32_axil_bridge.sv \
    --exe "$PWD/$src/bridge_test.cpp" -o bridge_test
make -s -C "$out/bridge" -f Vrv32_axil_bridge.mk -j"${JOBS:-2}"
"$out/bridge/bridge_test" | tee "$out/bridge.log"
cc=${RISCV_CC:-riscv-none-elf-gcc}
for node in A B; do
    "$cc" -march=rv32im_zicsr -mabi=ilp32 -nostdlib \
        -Wl,--no-relax,-n,-Ttext=0x80000000,-e,_start "-DNODE_$node" \
        software/soc/text_pair/node.S -o "$out/$node.elf"
done
verilator --cc --assert -Wall -Wno-UNUSED -Wno-STMTDLY \
    -f sim/scripts/rv32_ooo_core.f rtl/soc/rv32_axil_bridge.sv "$src/text_node.sv" \
    --top-module text_node --Mdir "$model"
make -s -C "$model" -f Vtext_node.mk -j"${JOBS:-2}" Vtext_node__ALL.a
inc=${VERILATOR_ROOT:-/usr/share/verilator}/include
g++ -std=c++14 -O2 -I"$inc" -I"$inc/vltstd" -I"$model" -Isim/tb \
    "$src/pair.cpp" sim/tb/sim_mem.cpp "$inc/verilated.cpp" "$model/Vtext_node__ALL.a" -o "$out/pair"
for mode in normal stalled cut corrupt; do
    "$out/pair" "$out/A.elf" "$out/B.elf" "$mode" | tee "$out/$mode.log"
done
