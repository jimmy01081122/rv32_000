#!/usr/bin/env bash
# Native device-ordering regression, using both frozen experiment builds.
set -euo pipefail
src=$(cd "$(dirname "$0")" && pwd)
base=${1:-build/experiments/soc-mmio-order-v1/build-v1}
out=${2:-build/soc/order}
mkdir -p "$out"
python3 -c 'from pathlib import Path; import sys; Path(sys.argv[1]).unlink(missing_ok=True)' "$out/results.json"
bash "$src/run_pins.sh" | tee "$out/pins.log"
for mode in normal assert; do
    sim="$base/sim-$mode/rv32_ooo_sim"
    python3 verification/soc/check_mmio_order.py --sim "$sim" --out "$out/native-$mode"
    python3 "$src/check_faults.py" --sim "$sim" --out "$out/fault-$mode"
    python3 "$src/check_mixed.py" --sim "$sim" --out "$out/mixed-$mode"
done
cmp "$out/mixed-normal/commit.trace" "$out/mixed-assert/commit.trace"
python3 "$src/compare.py" "$out"
