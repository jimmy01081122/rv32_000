# D · ROB-head store at AGU capture

The ROB exposes a valid, incomplete, nonfaulting store at its head. The LSU checks its full tag against a dispatched store queue slot. On the first aligned AGU capture, it may offer the store if the external port is idle and the previous arbitration has no queued or held request. A stalled offer claims its slot, which retains priority and the registered payload until acceptance. The single in-flight tracker owns the accepted write. A successful memory response authorizes normal ROB retirement, and an access fault completes through the existing exception path.

The [manifest](manifest.json) binds D to C. The [results](../../docs/evidence/lsu-d-head-store-v1/README.md) include the common-clock comparison and raw evidence.

## Functional replay

Use the repository root as the working directory. For a fresh measurement, restore C's verified functional archive to recover the fixed ELF corpus and parent profiles. Build and qualify D with Verilator 4.038, G++ 11.4.0, Spike v1.1.0 and the project's FP toolchain. Start from a clean commit and use fresh output directories.

```sh
e=experiments/lsu-d-head-store-v1
b=build/experiments/lsu-d-head-store-v1
python3 scripts/build_experiment_sim.py --experiment "$e/manifest.json" --out "$b/build-v1" --jobs 2
python3 "$e/check_head_store.py" --out "$b/pins"
python3 scripts/qualify_cpu_experiment.py --experiment "$e/manifest.json" --build-summary "$b/build-v1/summary.json" --out "$b/qualification-v1"
python3 scripts/measure_cpu_experiment.py --experiment "$e/manifest.json" --build-summary "$b/build-v1/summary.json" --out "$b/measurement-10000ps-v1" --period-ps 10000 --jobs 2
python3 "$e/review.py" --output "$b/review.json"
```

## Physical replay

Use sv2v v0.0.12 and Yosys 0.9 for structural checks. For ASAP7 mapping and OpenROAD, make the pinned ORFS revision available at `/orfs-source` and the binaries and platform at `/OpenROAD-flow-scripts`. The mapper verifies the project's tool and library digests before use. D uses 5,500 ps TT synthesis constraints and 14,000 ps TT construction constraints. The independent clock check uses 10,000 ps for the functional comparison.

```sh
python3 scripts/lower_baseline_rtl.py --experiment "$e/manifest.json" --out "$b/lowering/D.v"
yosys -s "$e/structural.ys" > "$b/lowering/structural.log"
python3 "$e/map_core.py" --out "$b/mapping-v1"
python3 "$e/route_core.py" grt --from "$b/mapping-v1" --out "$b/grt"
python3 "$e/timing.py" mapped --stage "$b/grt"
python3 "$e/route_core.py" eco --from "$b/grt" --out "$b/eco"
python3 "$e/route_core.py" guard --from "$b/eco" --out "$b/guard"
python3 "$e/timing.py" global-route --stage "$b/guard"
```

Each timing corner runs in a separate OpenROAD process. The route uses the verified shared FPU, the established 40 ps hold-repair margin and the ready-input guard with a connectivity audit. The timing report records every request-port group alongside the full-core setup and hold reports.

Use the same OpenROAD environment and saved guard database to check the adjacent clock periods. The two trials run in a fresh process per corner with the baseline I/O and clock constraints.

```sh
bash "$e/check_clock_boundary.sh"
python3 "$e/review_physical.py" --base "$b" --output "$b/review-physical.json"
cmp "$b/review-physical.json" docs/evidence/lsu-d-head-store-v1/physical/review.json
```

To replay the physical review from the repository archives, extract `physical/{mapping-v1,grt,eco,guard,timing-global-route,clock-boundary}.tar.gz` from the evidence directory at the repository root. Then run the two Python review and comparison commands above. This review requires Python and the archived reports and databases.

## System execution time at the qualified clock

The fixed 10,000 ps instruction and data service time applies at both core periods. Keep the 10 ns D run for the cycle comparison with C. Use the 9,900 ps run for D's elapsed-time comparison with the original 10 ns baseline. The reviewer checks the clock boundary against the physical review and computes each speedup from both measured cycle counts and both periods.

```sh
python3 scripts/measure_cpu_experiment.py --experiment "$e/manifest.json" --build-summary "$b/build-v1/summary.json" --out "$b/measurement-9900ps-v1" --period-ps 9900 --jobs 2
python3 "$e/review.py" --period-ps 9900 --output "$b/review-9900ps.json"
```

To replay this score using existing measurements, restore C and D's functional archives as described in the evidence README, including `measurement-9900ps.tar.gz`, then run only the second command and compare the JSON with `docs/evidence/lsu-d-head-store-v1/review-9900ps.json`.
