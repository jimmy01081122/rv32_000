# RISC-V mobile communication SoC

The project aims to build an interactive mobile communication device around our
SystemVerilog RV32 core. The planned SoC connects display, input, video, audio
and communication devices through AXI4-Lite control registers. Firmware, drivers,
an RTOS port, a custom RTOS and applications are planned. The primary visualization
follows one program operation down to SoC transactions and component state.
The 3D handset remains available for input and display tests.

**[Replay one Bash command through two RV32 SoCs](sim/flow/README.md)** —
run `python3 sim/flow/pack.py` and open `build/soc/flow/rv32-trace.html`.
Follow a UTF-8 byte from a Linux host pipe through bare-metal firmware, CPU
instructions, AXI4-Lite and the link to the receiving FIFO and acknowledgement.

**Current state** — The [bare-metal SoC](verification/soc/s1/README.md) connects the
out-of-order RV32IMF + Zicsr core to boot ROM, SRAM, TEST, a byte-stream UART,
key events and RGB565 scanout. A host AXI4 model supplies external RAM.
The [device map](docs/S1_INTERFACES.md) specifies access rules and the prototype
display registers. The [3D handset](sim/handset/README.md) runs a bare-metal
counter with keyboard and pointer input. An [optional cache configuration](verification/soc/s2/README.md)
adds separate 8 KiB two-way instruction and data caches. The [machine-mode BSP](verification/soc/s3/README.md)
handles timer, key and frame interrupts on the RTL SoC. The offline handset still polls.
[Two complete SoCs](verification/soc/s4/README.md) exchange UTF-8 text through RTL
FIFOs and a simulated link. Firmware handles framing, retries and duplicate
suppression. The terminal client runs both boards. The 3D chat interface and
RTOS selection remain open.
Development uses open-source tools and the current host.
Tape-out remains outside the agreed scope.

**[From RV32 instructions to LCD pixels](sim/flow/pixels/README.md)** —
run `python3 sim/flow/pixels/pack.py` and open `build/soc/pixels/rv32-pixels.html`.
Select any pixel and scrub through its last store from instruction fetch
through register renaming, ROB head authorization and retirement. Continue
to page submission, DMA and scanout or highlight pixels written by the same PC.

## Start here

| Document | Purpose |
| --- | --- |
| [Project plan](PLAN.md) | Agreed scope, decision process and next milestones |
| [SoC block diagram](docs/figures/mobile-soc.svg) | Existing RTL, proposed peripherals, media paths and host models |
| [SoC architecture and demo](docs/MOBILE_SOC.md) | Proposed hardware, software, 3D data flow and acceptance tests |
| [Cross-layer replay](sim/flow/README.md) | Build the offline viewer, recapture RTL events and verify the trace |
| [3D handset](sim/handset/README.md) | Build the offline WebGL client, replay RTL frames and run live Verilator |
| [Counter and cache verification](verification/soc/s2/README.md) | Pixel comparisons, cache probes and first-frame timing |
| [S3 interrupt verification](verification/soc/s3/README.md) | Machine timer, key and frame IRQs, precise exceptions and BSP |
| [S4 dual-SoC chat](verification/soc/s4/README.md) | Terminal client, RTL FIFOs, firmware protocol and fault injection |
| [Early two-node text exchange](verification/soc/text_pair/README.md) | Bare-metal firmware, bridge checks, backpressure and negative controls |
| [Fetch recovery and FENCE.I](experiments/soc-fetch-recovery-v1/README.md) | Delayed response tests, CSR isolation and cycle comparison against E |
| [AXI4-Lite FIFO ordering](verification/soc/mmio_fifo/README.md) | Read side effects, progress tests and issue policy comparison |
| [Device ordering diagnostic](docs/evidence/soc-mmio-preflight/README.md) | Reproduce the speculative access hazard on E |
| [Current status](docs/STATUS.md) | Implementation evidence, gaps and next decisions |

## CPU research archive

| Document | Purpose |
| --- | --- |
| [Incoming head-load experiment E](docs/evidence/lsu-e-incoming-head-v1/README.md) | All 27 workloads, CRC32 issue order, response paths and reset hold repair |
| [Incoming load responses on C](docs/evidence/lsu-c-response-eligibility/README.md) | Eligible ROB-head responses by destination, write-port checks and next-edge retirement |
| [Load dependencies on C](docs/evidence/lsu-c-load-dependencies/README.md) | Load writeback, dependent issue and blocked ROB-head edges across Embench and FP32 |
| [C and D physical comparison](docs/evidence/lsu-c-head-v1/physical/README.md) | Three-corner global-route timing, area and matched LSU request paths |
| [Head-store experiment D](docs/evidence/lsu-d-head-store-v1/README.md) | All 27 workloads at 100 and 101.01 MHz with fixed memory service time |
| [C store retirement timing](docs/evidence/lsu-c-store-diagnosis/README.md) | Operand readiness, bus arbitration, write response and retirement across all 27 workloads |
| [Head-load retirement experiment C](docs/evidence/lsu-c-head-v1/README.md) | Paired ROOM comparison, complete 27 workloads and structural checks |
| [ROB-space arbitration results](docs/LSU_ROB_ROOM_REVIEW.md) | Full 100 MHz workload results and parent comparisons |
| [LSU arbitration experiment](experiments/lsu-load-arb-v1/README.md) | Full functional/cycle results; FP32 gain and Embench regression, physical gate unmeasured |
| [Arbitration regression diagnosis](docs/LSU_ARBITRATION_DIAGNOSIS.md) | Raw-cycle store costs, cancelled speculative reads and proposed ROB-space guard |
| [Current critical paths](docs/CRITICAL_PATHS.md) | ROB-space setup/hold paths and archived A+B comparison |
| [A+B experiment and divider diagnosis](docs/LSU_AB_REVIEW.md) | Completed functional/PPA/two-clock results, PID arbitration mechanism and next choices |
| [A+B architecture diagram](docs/ARCHITECTURE_MAP.md) | A+B datapath, capacities, measured bottlenecks and candidate improvement directions |
| [Earlier bottleneck study](docs/BOTTLENECK_ANALYSIS.md) | November 6 B-reference analysis and links to the completed A+B result |
| [Directions 1/3/5 first study](docs/OPTIMIZATION_135_STUDY.md) | Completed isolated A common-flow comparison, verified FP observations and native path analysis |
| [Architecture](architecture_spec.md) | Current implementation inventory and architectural requirements |
| [Micro-operations](uop_spec.md) | Implemented packet types and their limitations |
| [Workloads](docs/WORKLOADS.md) | Approved suites and planning targets; open measurement contracts |
| [LSU candidate review](docs/LSU_OPTIMIZATION_REVIEW.md) | Fixed six-case memory sensitivity and concrete hardware options |
| [B complete validation](docs/LSU_B_COMPLETE_VALIDATION.md) | Completed FPU proof, same-flow timing, two full workload points and unmet performance targets |
| [B timing diagnosis](docs/LSU_B_TIMING_DIAGNOSIS.md) | Replayed corner results, FP mapping sensitivity, FF hold limits and next choices |
| [LSU interface fixes](docs/LSU_INTERFACE_FIX.md) | Backpressure / precise access faults, assertion-enabled tests and regression evidence |
| [FIR/BiCG bottleneck review](docs/FMA_BOTTLENECK_REVIEW.md) | Dynamic instruction savings, load-response/store-retirement waits and observer validation |
| [FMA contraction review](docs/FMA_CONTRACTION_REVIEW.md) | Matched off/fast cycles, numerical differences and corrected finite FMA checks |
| [Progress and baseline review](docs/PROGRESS_REVIEW.md) | Evidence gates, current blockers and decisions for discussion |
| [Session handoff](docs/SESSION_HANDOFF.md) | Environment bring-up evidence and reproduction details |
| [Documentation index](docs/README.md) | Current documents and historical references |

## CPU implementation snapshot

| Component | Current implementation |
| --- | --- |
| Fetch / decode / rename / dispatch / retirement | One instruction per cycle at each boundary |
| ROB | 16 entries; 12-bit sequence number |
| Integer / FP physical registers | 48 × 32 bits each |
| Integer / FP issue queues | 8 / 4 entries |
| Frontend | 8-entry instruction FIFO, 4-entry fetch tracking, 64-entry BTB and 64-entry two-bit BHT |
| Integer / FP PRF interfaces | 4 read / 3 write ports; 4 read / 2 write ports |
| Store queue | 16 allocated slots |
| Load tracking | One external transaction, one response buffer and 16 ROB-indexed slots for deferred device reads |
| Data-memory requests | At most one outstanding transaction |

Integer and FP execution can overlap; sustained retirement IPC is at most one.
The `LQ_ENTRIES` and PRF-port constants do not fully describe the instantiated
structures; see the architecture inventory before changing their values.

E can write back and retire an eligible head load on the incoming response edge. At 100 MHz E reaches **1.092029× Embench and 1.130845× FP32** relative to AP5B. One additional reset buffer resolves the FF hold violation at global route. Area is **0.991344×** AP5B. [E measurements and limitations](docs/evidence/lsu-e-incoming-head-v1/README.md).

C retires a registered external head-load response. D also lets an eligible head store issue on its first aligned AGU edge. At 100 MHz their Embench and FP32 speedups relative to the original baseline are **1.079442× and 1.111306× for C** and **1.080791× and 1.111253× for D**. The paired global-route measurements identify how the shortcut affects the EX0-to-memory path. [Measured timing and area](docs/evidence/lsu-c-head-v1/physical/README.md).

The ROOM parent uses a ROB-space guard on bounded load arbitration. Full-core
and all27 gates pass at clean `3c87e71`: nominal Embench/FP32 ratios are
**1.076286× / 1.109010×** original baseline, improving both families over A+B.
Statemate retains a 0.526% regression against A+B; see the [complete review](docs/LSU_ROB_ROOM_REVIEW.md).
This candidate qualifies both 10 ns and 9.8 ns on the common global-route flow. Its standard-cell area is 21,498.75 µm² (0.973626× original). See the [physical and workload results](docs/LSU_ROB_ROOM_PHYSICAL.md). For the previous arbitration v1,
all 27 workloads and functional regression pass; nominal Embench/FP32
ratios are 1.070636×/1.101087× original baseline. This improves FP32 but regresses
Embench against A+B; see the [arbitration review](docs/LSU_ARBITRATION_REVIEW.md).
A+B combines response handoff
and head-store marking; its
[complete experiment](docs/LSU_AB_REVIEW.md) passes the agreed research checks.
At 100 MHz it reaches 1.073943× Embench and 1.088248× FP32 with 0.981066×
original-baseline cell area. Both performance targets remain unmet, and PID
regresses against A. The frozen baseline remains unchanged.

The current RTL contains AP5B registered load responses. Its frozen post-LSU
global-route research baseline is 10 ns (100 MHz), 22,081.1184 µm², with all
27 formal workloads passing; see the [evidence](docs/evidence/2026-10-18/post-lsu-baseline/README.md).
Archived AP5A MHz, area, power and
benchmark numbers are linked from [historical reports](reports/README.md).

## Reproducible development

Run these commands from the repository root on a host with Git, Make, Bash and Docker:

```bash
make deps-init
make docker-build
make check-env
make lint smoke
make test diff-test diff-selftest coremark-smoke
make synth
python3 scripts/test_workflow_guards.py
```

The separate RV32IMF benchmark toolchain can be built with
`make docker-build-fp`, checked with `make check-fp-env`, and used with
`make qualify-embench-fp-reference`. The approved 19-workload suite passes native,
Spike and DUT self-checks in a [clean-commit rerun](docs/evidence/2026-10-17/embench-approved-rerun/README.md).
The post-LSU performance and global-route contracts are frozen; see the
[qualification status](docs/PROGRESS_REVIEW.md).

`make qualify-fp-balanced-dut JOBS=4` builds and numerically checks the selected
FP32 4+4 kernels on native, Spike and DUT. All eight provisional daily cases
pass; [archived results](docs/evidence/2026-10-17/fp32-balanced-qualification/README.md)
include every output, independent references and source identities. The v1
[contract](baselines/ap5b-post-lsu-v1/manifest.json) freezes their sizes, tolerances
and ELF bytes; its formal eight-case run also passes.

`make compare-fp-contraction JOBS=4` first checks exact finite FMA results/flags,
then runs matched off/fast qualifications on the same RTL. The
[FMA review](docs/FMA_CONTRACTION_REVIEW.md) records the cancellation fix,
8/8 passes per mode and diagnostic 1.113x cycle speedup from compiler contraction.
The approved main FP32 policy is `-ffp-contract=fast -fno-fast-math` (also the
qualifier default); use `--fp-contract off` for sensitivity checks. The post-LSU
baseline is frozen. Independent A, B and A+B studies now have complete
functional and global-route research reviews; the [A+B comparison](docs/LSU_AB_REVIEW.md)
uses shared FPU mapping, hold40 and the same ready guard. Both performance
goals remain unmet. A+B was the qualified parent for the arbitration experiment at 100 MHz,
with five individual regressions against A retained for review. Faster qualified
CPU clocks require two cycles to sample the fixed 10 ns memory service and
produce slower system time on these complete suites.

Complete shared-FPU implementation equivalence after reset passes within its
stated two-state model. Full ISA/IEEE-754 coverage remains separate. Earlier
physical flows and failures remain archived with their own source identities.

`make profile-fp-bottlenecks JOBS=4` adds read-only FIR/BiCG cycle observations
and checks that observer on/off runs preserve the qualified output and timing.
The [wait analysis](docs/FMA_BOTTLENECK_REVIEW.md) accounts for the removed
instructions and exposed retirement gaps; no RTL optimization is included.
`make profile-lsu-candidates JOBS=4` uses the six already-qualified inputs at
response delays 1/2/4. Its [review](docs/LSU_OPTIMIZATION_REVIEW.md) separates
18/18 historical normal-response passes from the reproduced interface defects, and
compares A/B/C options. The source-locked historical runner rejects newer RTL.
The [interface fixes](docs/LSU_INTERFACE_FIX.md) close the two defects with 48
assertion-enabled cases; rerun with `make check-lsu-interface JOBS=4` and
`python3 scripts/test_lsu_interface.py`. The approved performance/area targets remain unmet after the independent A/B/AB studies; subsequent direction is selected jointly.

The simulation and generic-synthesis images are separate. For a proxy/private CA:

```bash
make docker-build PROXY_CA=/path/to/combined-ca-bundle.pem
```

The CA is a build secret. `SIM_IMAGE`, `SYN_IMAGE` and `JOBS` are Make overrides;
versions are recorded in [toolchain.lock](toolchain.lock). The simulator build is
incremental. After switching to an incompatible tool image, rebuild it explicitly.

Useful individual commands:

```bash
make sim ELF=build/tests/store_forwarding.elf SIM_ARGS="+dmem-latency=3 +dmem-rand-delay=5"
make coremark ITER=10 OPT=-O3
make embench-run EMBENCH_BENCH=crc32
make embench-run
```

`make coremark` produces development measurements. A fixed iteration count does
not by itself satisfy CoreMark reporting rules. `make embench-run` currently runs
the existing 14-workload subset. The approved general embedded suite contains
all 19 workloads; use `make qualify-embench-fp-dut` for its functional checks.

## Verification and physical scope

The 2026-10-16 bring-up passed 18 directed workloads, 18 corresponding Spike
comparisons, comparator self-tests, 24 memory-delay configurations, lint and
generic synthesis. Evidence and limits are recorded in the session handoff.
These checks do not establish complete RV32IMF or machine-mode conformance.

Fresh ACT4 generation requires a prepared image with Sail 0.13.1 and the pinned
framework's generator dependencies:

```bash
make check-signoff-env ACT_IMAGE=your-prepared-act4-image
make act4-run ACT_IMAGE=your-prepared-act4-image
# Existing regression/archive workflow; requires a clean working tree:
make signoff ACT_IMAGE=your-prepared-act4-image
```

The existing `signoff` target has legacy acceptance thresholds and does not
implement the proposed dual-performance milestone. Its ACT4 set excludes F;
the differential parser does not yet compare trap cause/tval. Full ACT4 and
detailed-route qualification remain open.

The [GitHub workflow](.github/workflows/README.md) runs on pushes to `main` and
pull requests targeting `main`. The [ASAP7 flow](physical/asap7/README.md) is a
separate pinned environment. Its portable post-LSU runner and report controls are
available; the full-core global-route research baseline is qualified. Detailed
routing, workload power and full architectural coverage remain separate work.

## License

Project code uses the [MIT license](LICENSE). Vendored benchmarks and frameworks
retain their own licenses; consult their source trees before redistribution.
