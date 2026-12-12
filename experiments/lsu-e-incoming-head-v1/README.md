# E · Retire an incoming head load on the response edge

The measured candidate is `15f9ee3316647d5191906659786b33805ba3060e`, based on C at `26cfe17`. The RTL changes are confined to LSU, ROB and their core wiring. The ROB exposes an incomplete, exception-free load at the head in RUN. The LSU compares the complete in-flight tag against the registered head tag. It requires a successful live handshake, no flush, no competing LSU completion and no simultaneous write to the same physical register in the same bank. The handshake already requires an empty response buffer. The incoming result drives load completion and retirement and suppresses a second buffered completion. C's registered response path remains available. Memory timing, issue policy and retirement width are unchanged.

The measured manifest inherited D's descriptive `hypothesis` sentence. The current manifest corrects that sentence. The [original bytes](../../docs/evidence/lsu-e-incoming-head-v1/measured-manifest.json) must match the measured commit and all three run summaries. The reviewer checks every other field against the current contract, including E's load policy, parent, RTL and build inputs.

## Recheck published evidence

Use Python 3.10+ at the recorded checkout path `/workspace/rv32_000` with the measured commit available. Start with an empty build directory. The C archive also restores the shared directed test ELFs. The original AP5B measurement directory must be present in the checkout.

```sh
e=experiments/lsu-e-incoming-head-v1
d=docs/evidence/lsu-e-incoming-head-v1
c=docs/evidence/lsu-c-head-v1
for dir in "$c" "$d"; do (cd "$dir" && sha256sum --strict --quiet -c SHA256SUMS); done
tar xzf "$c/functional.tar.gz"
tar xzf "$d/functional.tar.gz"
out=$(mktemp -d)
python3 "$e/review.py" --output "$out/review.json"
cmp "$d/review.json" "$out/review.json"
for part in guard reset-guard; do tar xzf "$d/$part.tar.gz" -C "$out"; done
python3 "$e/physical_review.py" --compact-archive --base "$out" --output "$out/physical.json"
cmp "$d/physical.json" "$out/physical.json"
```

Both pre- and post-repair databases, their timing reports and the mapping and route receipts are archived. The compact archive retains the recorded SHA-256 of each intermediate grt/eco database and SDC. The original full review verified those four files directly. Omit `--compact-archive` for a fresh run with the intermediate files present. The physical worker records completion separately from timing qualification. The reviewer checks the routed database, timing inputs, corner report hashes, signed slack, electrical checks and constraints independently.

## Rebuild the measured experiment

Use a clean tree at the measured commit with the additional E test and review drivers from this revision available outside the source tree. Set `kit` to their absolute directory. Use the pinned simulation environment, shared C tests and workload assets. Restore C's functional archive as above. For the CRC32 observer also restore the [C simulator objects](../lsu-c-response-eligibility/README.md#rerun-c). The final review commands run from the evidence revision against the resulting build tree.

```sh
e=experiments/lsu-e-incoming-head-v1
b=build/$e
m="$e/manifest.json"
python3 scripts/build_experiment_sim.py --experiment "$m" --out "$b/build-v1" --jobs 2
python3 scripts/qualify_cpu_experiment.py --experiment "$m" --build-summary "$b/build-v1/summary.json" --out "$b/qualification-v1"
python3 scripts/measure_cpu_experiment.py --experiment "$m" --build-summary "$b/build-v1/summary.json" --out "$b/measurement-10000ps-v1" --period-ps 10000 --jobs 2
bash "$kit/check_pins.sh" "$b/pins" > "$b/pins.log"
fixture=$(mktemp -d)
tar xzf docs/evidence/lsu-c-response-eligibility/responses.tar.gz -C "$fixture"
python3 "$kit/check_edges.py" --fixture "$fixture" --out "$b/edges" --sim "$b/build-v1/sim-assert/rv32_ooo_sim"
python3 "$kit/crc_trace.py" --out "$b/crc-full"
```

The observer verifies the original simulator by relinking before changing only the host harness. It records the first 1,800 ROI clocks and every complete interval between successive integer EX0 admissions of the load at `80000a9c`. Offsets start at zero on that load. A zero event field means no observation before the next load. Both entire CRC32 runs must reproduce their original logs, memory audits and profiles byte for byte. The intervals describe issued instructions and may include speculation.

Use the project's sv2v and Yosys environment for structural checks. Use the pinned [physical environment](../lsu-d-head-store-v1/README.md) for the remaining commands. Both trees must see the same build outputs. After the common route, run the additional physical-only repair with this revision's E scripts in the canonical repository directory. The repair consumes the prior stage's original input bytes, including the measured manifest. Copy the reset driver after the common route has finished as shown below.

```sh
flow=experiments/lsu-d-head-store-v1
python3 scripts/lower_baseline_rtl.py --experiment "$m" --out "$b/lowering/E.v"
sed 's|lsu-c-head-v1/lowering/C|lsu-e-incoming-head-v1/lowering/E|' experiments/lsu-c-head-v1/structural.ys > "$b/lowering/check.ys"
yosys -s "$b/lowering/check.ys" > "$b/structure.log"
python3 "$flow/map_core.py" --candidate E --out "$b/mapping-v1"
python3 "$flow/route_core.py" --candidate E grt --from "$b/mapping-v1" --out "$b/grt"
python3 "$flow/route_core.py" --candidate E eco --from "$b/grt" --out "$b/eco"
python3 "$flow/route_core.py" --candidate E guard --from "$b/eco" --out "$b/guard"
python3 "$flow/timing.py" global-route --stage "$b/guard"
bash "$kit/response_paths.sh" "$b/guard"
bash "$kit/response_paths.sh" "$C_GUARD" C "$b/response-paths-C"
cp "$kit/reset_guard.py" "$e/reset_guard.py"
python3 "$e/reset_guard.py"
python3 "$flow/timing.py" global-route --stage "$b/reset-guard"
bash "$kit/response_paths.sh" "$b/reset-guard"
bash "$flow/check_clock_boundary.sh" "$b/reset-guard" 9400 9500 9600 9700 9800 9900
```

Set `C_GUARD` to C's [archived guard stage](../../docs/evidence/lsu-c-head-v1/physical/README.md). The supplementary SS reports use the same constraints and parasitics as the nominal run. The pinned tool warns about the optional report field `nets`. Startpoints, endpoints and slack are present. [Results and limitations](../../docs/evidence/lsu-e-incoming-head-v1/README.md)
