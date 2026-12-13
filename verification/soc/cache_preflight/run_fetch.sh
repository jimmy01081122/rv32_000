#!/usr/bin/env bash
set -euo pipefail
# Run from the repository root.
src=$(cd "$(dirname "$0")" && pwd)
model=build/soc/cache-preflight/fetch
mkdir -p "$model"
verilator --cc --assert -Wall -Wno-UNUSED -Wno-STMTDLY \
    rtl/pkg/rv32_ooo_params.sv rtl/pkg/rv32_ooo_types.sv \
    rtl/frontend/rv32_ooo_frontend.sv "$src/fetch_top.sv" \
    --top-module fetch_top --Mdir "$model" --exe "$src/fetch_test.cpp" -o fetch_test
make -s -C "$model" -f Vfetch_top.mk -j"${JOBS:-2}"
"$model/fetch_test"
