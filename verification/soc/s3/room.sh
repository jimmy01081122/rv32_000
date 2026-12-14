#!/usr/bin/env bash
# Exercise the current LSU and real ROB using the original occupancy sweep.
set -euo pipefail
cd "$(dirname "$0")/../../.."
out="$PWD/build/soc/s3/room"
mkdir -p "$out"
cp verification/unit/lsu_rob_room_top.sv "$out/lsu_marking_top.sv"
verilator --cc --exe --assert -Wall -Wno-UNUSED -Wno-STMTDLY -Wno-PINCONNECTEMPTY \
    --top-module lsu_marking_top --Mdir "$out" -o lsu_unit \
    -CFLAGS "-O2 -DLSU_PRECISE_STORE_FAULTS" +define+ROOM_CANDIDATE \
    rtl/pkg/rv32_ooo_params.sv rtl/pkg/rv32_ooo_types.sv rtl/lsu/rv32_ooo_lsu.sv \
    rtl/rob/rv32_ooo_rob.sv "$out/lsu_marking_top.sv" "$PWD/verification/unit/test_lsu_rob_room.cpp"
make -s -C "$out" -f Vlsu_marking_top.mk -j"${JOBS:-2}"
"$out/lsu_unit" 1 "$out/trace.csv" > "$out/cases.log"
tail -1 "$out/cases.log"
