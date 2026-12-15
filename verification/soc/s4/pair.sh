#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
out="$PWD/build/soc/s4"
inc=${VERILATOR_ROOT:-/usr/share/verilator}/include
model="$out/model"
g++ -std=c++14 -O2 -UNDEBUG -I"$inc" -I"$inc/vltstd" -I"$model" -I"$out" \
    verification/soc/s4/pair.cpp "$inc/verilated.cpp" "$model/Vrv32_s1_soc__ALL.a" -o "$out/pair.new"
mv "$out/pair.new" "$out/pair"
cd "$out"
./pair "$@"
