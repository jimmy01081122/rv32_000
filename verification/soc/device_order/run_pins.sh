#!/usr/bin/env bash
set -euo pipefail
src=$(cd "$(dirname "$0")" && pwd)
dst=build/soc/mmio-pins
mkdir -p "$dst"
verilator --cc --exe --assert -Wall -Wno-UNUSED -Wno-PINCONNECTEMPTY \
    rtl/pkg/rv32_ooo_params.sv rtl/pkg/rv32_ooo_types.sv rtl/lsu/rv32_ooo_lsu.sv \
    "$src/device_top.sv" "$src/device_test.cpp" --top-module device_top --Mdir "$dst"
make -s -C "$dst" -f Vdevice_top.mk -j"${JOBS:-2}"
"$dst/Vdevice_top"
