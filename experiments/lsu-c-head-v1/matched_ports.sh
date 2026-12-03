#!/usr/bin/env bash
# Run at the measured core's source root, inside the pinned tool environment.
set -euo pipefail
stage=$(realpath "$1")
export RV32_ROOT="$PWD"
export RV32_ODB="$stage/results/asap7/rv32_post_lsu_v1/base/5_1_grt.odb"
export RV32_REPORT_DIR="$stage/matched-pairs-ss"
export RV32_CORNER=SS RV32_PERIODS_PS=10000
driver=$(realpath "$(dirname "$0")/matched_ports.tcl")
openroad=/OpenROAD-flow-scripts/tools/install/OpenROAD/bin/openroad
mkdir "$RV32_REPORT_DIR"
receipt="$RV32_REPORT_DIR/inputs.sha256"
sha256sum "$RV32_ODB" "$openroad" "$driver" "$RV32_ROOT"/physical/asap7/baseline/{report,timing_common}.tcl > "$receipt"
"$openroad" -exit -no_init -threads 1 "$driver" > "$RV32_REPORT_DIR/openroad.log" 2>&1
sha256sum --quiet --strict -c "$receipt"
