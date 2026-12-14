#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
out="$PWD/build/soc/s1"
src="$PWD/verification/soc/s1"
python3 scripts/s1_constants.py "$out"
python3 -m unittest discover -s "$src" -v
unit() {
    local top=$1 test=$2
    shift 2
    verilator --cc --assert -Wall -Wno-UNUSED -I"$out" --Mdir "$out/$top" \
        --top-module "$top" "$@" --exe "$src/$test.cpp" -CFLAGS "-I$out -UNDEBUG" -o run
    make -s -C "$out/$top" -f "V$top.mk" -j"${JOBS:-2}"
    "$out/$top/run" | tee "$out/$test.log"
}
unit rv32_axil_regs regs rtl/soc/rv32_axil_regs.sv
unit rv32_s1_uart uart rtl/soc/rv32_s1_fifo.sv rtl/soc/rv32_s1_uart.sv
unit rv32_s1_input input rtl/soc/rv32_s1_fifo.sv rtl/soc/rv32_s1_input.sv
unit rv32_s1_display display rtl/soc/rv32_s1_display.sv
unit rv32_s1_axi axi rtl/soc/rv32_s1_axi.sv
