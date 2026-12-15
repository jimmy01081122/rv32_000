#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
out="$PWD/build/soc/s4"
src="$PWD/verification/soc/s4"
python3 scripts/s1_constants.py "$out"
gcc -std=c11 -O2 -Wall -Wextra -Werror -Isoftware/soc/s4 software/soc/s4/transport.c \
    "$src/transport_test.c" -o "$out/transport-test"
"$out/transport-test"
verilator --cc --assert -Wall -Wno-UNUSED -I"$out" --Mdir "$out/unit" \
    --top-module rv32_s4_comm rtl/soc/rv32_s1_fifo.sv rtl/soc/rv32_s4_comm.sv \
    --exe "$src/unit.cpp" -CFLAGS "-I$out -UNDEBUG" -o run
make -s -C "$out/unit" -f Vrv32_s4_comm.mk -j"${JOBS:-2}"
"$out/unit/run"
