#!/usr/bin/env bash
set -eu
kit=$(cd "$(dirname "$0")" && pwd)
out=$(realpath -m "$1")
mkdir -p "$out"
verilator --cc --exe --assert -Wall -Wno-UNUSED -Wno-PINCONNECTEMPTY --top-module incoming_top --Mdir "$out" \
    rtl/pkg/rv32_ooo_params.sv rtl/pkg/rv32_ooo_types.sv rtl/lsu/rv32_ooo_lsu.sv "$kit/incoming_top.sv" "$kit/test_incoming.cpp"
make -s -C "$out" -f Vincoming_top.mk -j2
"$out/Vincoming_top"
