# Incoming external load response at the ROB head on C

This passive experiment uses the qualified C RTL at 100 MHz. Each benchmark replays the scored C command with identical ELF, memory and ROI settings. The harness samples the settled low phase before the rising edge. A sample belongs to the ROI according to the response edge, including follow-up verification across its closing boundary.

## Eligibility

1. The data port accepts the response to an outstanding external load. The CPU is running, the response succeeds, and reset, flush and transaction kill are clear.
2. The full transaction tag matches the valid, incomplete ROB head, including its sequence and slot. The head is a load with no pending exception. The single retirement slot is free. The in-flight request and ROB entry agree on PC, instruction and renamed destination.
3. The shared LSU completion channel and its integer and FP PRF write enables are idle. An existing completion writing the same physical destination also excludes the edge. The integer and FP banks are distinct. For an integer load to x0 the LSU completion channel is still required.
4. For every eligible edge the harness reconstructs byte/halfword selection and sign extension from the returning data and the instruction. On the next edge the original C must emit the matching registered completion, with the same physical destination when present, and retire that instruction with the expected architectural result. The tag, PC and instruction must agree.

The CSV partitions accepted load responses by the first exclusion or by eligible destination (INT, FP, x0). Store responses have their own count. Non-head and killed speculative responses are included in the total accepted load denominator. The earlier load-dependency study counted retired loads. The head-matched count also joins to the scored C profile's own-external-in-flight phase at the fixed 10 ns service point.

The opportunity percentage averages each workload's eligible responses divided by its original ROI cycles. The one-cycle subtraction sensitivity uses the geometric mean of `N / (N - E)`, with C's measured cycles `N` and eligible edges `E` per workload. It assumes each eligible edge independently removes a full cycle and all other scheduling stays fixed. Only a candidate implementation can establish execution time, timing and area.

## Reproduce the evidence

Use a fresh checkout. From its root, restore the original C corpus into an empty build directory. The reviewer also authenticates shared model inputs against the previous observation's build receipt.

```sh
c=docs/evidence/lsu-c-head-v1
prev=docs/evidence/lsu-c-load-dependencies
d=docs/evidence/lsu-c-response-eligibility
for dir in "$c" "$prev" "$d"; do (cd "$dir" && sha256sum --strict --quiet -c SHA256SUMS); done
tar -xzf "$c/functional.tar.gz"
replay=$(mktemp -d)
tar -xzf "$d/responses.tar.gz" -C "$replay"
python3 experiments/lsu-c-response-eligibility/review.py --out "$replay" --output "$replay/review.json"
cmp "$replay/review.json" "$d/review.json"
```

The five directed cases reconstruct every load response from the original C waveform with an independent reader. This reader checks actual PRF port pins, bus data and retirement information. The program in `loads.S` exercises signed and unsigned bytes and halfwords, an FP register and x0. The 200 ns data service with ready asserted every third cycle brings all six loads to the ROB head by the response. The fault cases use integer and FP load ELFs from the C qualification suite. Each must deliver a precise load access fault at the injected address. The redirect case uses 40 ns data service to exercise cancelled responses. Only the directed cases vary the memory environment.

Twelve additional controls change the observer's view of one verified response edge. They exercise same-slot/different-sequence tags, an outstanding head exception, absent handshake, flush, kill, response error, busy completion or PRF write ports, and a competing writer to the same or a different physical register. The test harness restores the original signal before advancing C. Each case checks its whole response stream, counter deltas and identical program output.

## Rerun C

The scored commands use the fixed checkout path `/workspace/rv32_000`. Use the pinned Verilator 4.038 / G++ 11.4.0 environment and xPack RISC-V GCC 15.2.0. Restore the model objects from the previously verified C archive, or generate them with the original simulator build. The relinked control must match the scored C executable by SHA-256. The review command above needs Python 3.10 or later.

```sh
cd /workspace/rv32_000
m=build/experiments/lsu-c-head-v1/build-v1/sim-normal
s=docs/evidence/lsu-c-store-diagnosis
(cd "$s" && sha256sum --strict --quiet -c SHA256SUMS)
tar -xzf "$s/store-edges.tar.gz" --wildcards "$m/*"
exp=experiments/lsu-c-response-eligibility
out=build/experiments/lsu-c-response-eligibility/reproduction
python3 "$exp/observe.py" build --out "$out"
python3 "$exp/observe.py" run --out "$out" --jobs 2
python3 "$exp/wavecheck.py" --out "$out" --cc riscv-none-elf-gcc
python3 "$exp/probes.py" "$out"
python3 "$exp/review.py" --out "$out" --output "$out/review.json"
cmp "$out/review.json" docs/evidence/lsu-c-response-eligibility/review.json
```

The published archive includes both simulator binaries, the generated harness and build receipt, the 27 raw benchmark outputs, counts and representative responses, the directed fixture ELF, uninstrumented-control VCDs and the separate guard probes. [Measurements and decision](../../docs/evidence/lsu-c-response-eligibility/README.md)
