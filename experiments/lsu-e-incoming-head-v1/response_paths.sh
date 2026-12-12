#!/usr/bin/env bash
set -euo pipefail
export RV32_ROOT="$PWD" RV32_CORNER=SS RV32_PERIODS_PS=10000
stage=$(realpath "$1")
variant=${2:-E}
case "$variant" in
    C|E) ;;
    *) echo "Expected C or E" >&2; exit 1 ;;
esac
export RV32_ODB="$stage/results/asap7/rv32_post_lsu_v1/base/5_1_grt.odb"
export RV32_REPORT_DIR="${3:-$stage/response-paths-SS}"
mkdir "$RV32_REPORT_DIR"
tool=/OpenROAD-flow-scripts/tools/install/OpenROAD/bin/openroad
"$tool" -exit -no_init -threads 1 "$(dirname "$0")/response_paths.tcl" > "$RV32_REPORT_DIR/openroad.log" 2>&1
for input in rdata valid error; do
    for group in integer_prf fp_prf commit; do
        path="$RV32_REPORT_DIR/dmem_rsp_${input}_to_${group}.rpt"
        if [[ $variant == C && $input == rdata ]]; then
            grep -q 'No paths found' "$path"
        else
            grep -q 'slack' "$path"
        fi
    done
done
