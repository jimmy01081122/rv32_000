#!/usr/bin/env bash
# Run at the repository root in the pinned OpenROAD environment.
set -euo pipefail
export RV32_ROOT="$PWD"
stage="${1:-$RV32_ROOT/build/experiments/lsu-d-head-store-v1/guard}"
if (( $# )); then shift; fi
export RV32_ODB="$stage/results/asap7/rv32_post_lsu_v1/base/5_1_grt.odb"
export RV32_PERIODS_PS="${*:-9800 9900}"
out="$stage/clock-boundary"
driver="$RV32_ROOT/physical/asap7/baseline/report.tcl"
openroad=/OpenROAD-flow-scripts/tools/install/OpenROAD/bin/openroad

mkdir "$out"
sha256sum "$RV32_ODB" "$driver" "${driver%/*}/timing_common.tcl" "$openroad" > "$out/inputs.sha256"
for corner in SS TT FF; do
    export RV32_CORNER="$corner"
    export RV32_REPORT_DIR="$out/$corner"
    mkdir "$RV32_REPORT_DIR"
    "$openroad" -exit -no_init -threads 1 "$driver" > "$RV32_REPORT_DIR/openroad.log" 2>&1
done
sha256sum --strict --quiet -c "$out/inputs.sha256"
