# Load results, issue and retirement on C

This diagnostic uses the normal C simulator at the scored 100 MHz operating point. Every instruction and data memory service parameter stays at 10 ns for each of the 27 benchmarks. The experiment relinks a host-side observer against C's generated model objects. The relink without instrumentation must reproduce the scored executable byte for byte. The reference RTL and the archived simulator inputs are pinned by the [C manifest](../lsu-c-head-v1/manifest.json).

## What an edge measures

An edge number labels the rising edge following a settled low phase. The observer follows tags across the entire program, including events preceding the opening marker. It reports retired operations within the original ROI, with the opening marker excluded and closing marker included. Head-wait counters use the ROI membership of the edge itself.

| Event | Evidence |
| --- | --- |
| External response | A successful, live load response is accepted by the data port. SQ-forwarded loads have a separate count. |
| Writeback (WB) | The registered load result is acknowledged on the completion bus. The complete ROB tag and, when present, the physical destination must match the producer. |
| Dispatch | Rename allocates a ROB entry and its physical source registers are bound to their latest producers. The observer identifies a load writer by register bank, physical register and allocation edge. |
| Issue | The integer or FP issue queue hands off to EX0. The observer matches the newly captured packet, including its PC, instruction and full tag. |
| Retirement | The registered commit trace after the edge matches the head instruction. Flushed consumers contribute no retired lifetimes. |

Each retired consumer is counted once, even when it uses two or three load sources. For a consumer whose latest source load wrote back strictly before dispatch, only the already-ready count is incremented. The issue-gap histogram, issuing queue and issue-to-retirement durations cover consumers whose latest load WB was on or after dispatch. These durations can include waiting for another operand or an execution resource.

The blocked-head counters classify the current head when it is valid, incomplete, unable to retire, and outside recovery and store acknowledgement wait. For a load-dependent head, the buckets progress from before the latest load WB, to its WB edge, intervening ready edges, the issue edge, and edges after issue. If WB and issue coincide, the edge belongs to the WB bucket. A load instruction can itself depend on another load. Load-head and dependent-head populations can therefore overlap. Counts are observed on C's schedule. A candidate's effect on total execution time needs a new run.

The independent directed controls run the uninstrumented C binary with VCD enabled and reconstruct IQ issue handshakes and committed architectural register dependencies. The streaming reader compares every counter and every saved example with the observer, then shifts one example issue edge and requires rejection. One FP program uses nominal memory and one integer/redirect program exercises 40 ns data responses. The controls cover the whole program.

## Reproduce

For archive review, use Python 3.10 or later and a fresh checkout of this branch. From its root, verify the [C reference](../../docs/evidence/lsu-c-head-v1/README.md) and the [observation bundle](../../docs/evidence/lsu-c-load-dependencies/README.md). Extract the C inputs in a checkout with an empty build directory.

```sh
c=docs/evidence/lsu-c-head-v1
d=docs/evidence/lsu-c-load-dependencies
(cd "$c" && sha256sum --strict --quiet -c SHA256SUMS)
(cd "$d" && sha256sum --strict --quiet -c SHA256SUMS)
tar -xzf "$c/functional.tar.gz"
replay=$(mktemp -d)
tar -xzf "$d/observation.tar.gz" -C "$replay"
exp=experiments/lsu-c-load-dependencies
python3 "$exp/review.py" --out "$replay" --output "$replay/review.json"
cmp "$replay/review.json" "$d/review.json"
```

To rebuild and run the measurements, mount the checkout at `/workspace/rv32_000` inside the pinned Ubuntu 22.04 simulation environment with Verilator 4.038 and host G++ 11.4.0. The scored workload commands record that absolute ELF path. The C functional bundle provides the benchmark and directed ELFs. Use a fresh observer output directory.

```sh
cd /workspace/rv32_000
exp=experiments/lsu-c-load-dependencies
out=build/experiments/lsu-c-load-dependencies-v1/reproduction
SIM_BUILD_DIR=build/experiments/lsu-c-head-v1/build-v1/sim-normal OBJCACHE= bash scripts/build_sim.sh 2
python3 "$exp/run.py" build --out "$out"
python3 "$exp/run.py" run --out "$out" --jobs 2
python3 "$exp/controls.py" "$out"
python3 "$exp/review.py" --out "$out" --output "$out/review.json"
cmp "$out/review.json" docs/evidence/lsu-c-load-dependencies/review.json
```

The archive contains both executables, the injected C++ harness, build receipt, all 27 counter and example files, benchmark stdout, memory audits, ROI profiles and the two compressed control waveforms. Rebuilding the model reproduces the scored C control. Benchmark stdout, memory audit and ROI profile digests are verified against the scored case before publishing any observation.
