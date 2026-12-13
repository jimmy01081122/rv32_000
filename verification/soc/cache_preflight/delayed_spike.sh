#!/usr/bin/env bash
# Exercise the same Spike checker with a delayed instruction and data port.
set -euo pipefail
export SIM=${1:?pass path to simulator}
out=${2:?pass output directory}
mkdir -p "$out"
cat > "$out/run-dut" <<'DRIVER'
#!/usr/bin/env bash
set -eu
exec "$SIM" "$@" +max-cycles=2000000 +core-period-ps=10000 \
    "+imem-response-ps=$((LATENCY * 10000))" \
    "+imem-interval-ps=$((INTERVAL * 10000))" +dmem-response-ps=30000
DRIVER
chmod +x "$out/run-dut"
for pair in 3:1 4:1 9:4; do
    export LATENCY=${pair%:*} INTERVAL=${pair#*:}
    dst="$out/$LATENCY-$INTERVAL"
    python3 scripts/run_spike_diff.py --sim "$out/run-dut" --out "$dst" --json > "$dst.log"
    python3 - "$dst/diff_results.json" <<'PY'
import json, sys
result = json.load(open(sys.argv[1]))
print(sys.argv[1], result['passed'], '/', result['total'])
if result['passed'] != 18 or result['total'] != 18 or not result['all_passed']:
    raise SystemExit(1)
PY
done
