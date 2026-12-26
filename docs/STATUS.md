# Current project status

## CPU cycle replay · 2026-12-26

The [pixel inspector](../sim/flow/pixels/README.md) now shows the last store
for every pixel from fetch through retirement. The same instruction takes
21 cycles at (0, 0) and 32 at (162, 210). The latter hits the instruction
cache and has ten older ROB entries at dispatch. The capture validates all
76,701 frame writes. Filtering out the new probes gives a byte-identical match
to the previous raw stream. Eleven negative controls and the six-width browser
checks passed. These are S2 first-frame observations with the same RTL design.
Full CPU and physical regressions were not rerun.

## Instruction to pixel · 2026-12-23

The [S2 pixel inspector](../sim/flow/pixels/README.md) links each of the first
frame’s 76,800 pixels to its last store and the page submission. Two captures
matched byte for byte. The DMA stream and scanout matched reconstructed frame
memory and the archived CRC. The five negative controls, browser checks,
ordinary cache-enabled SoC lint and S4 replay browser checks passed. The
separate S4 terminal and S2 display cases have not been combined. This run
covers the first frame only. No full CPU regression or physical run was made.

## Cross-layer visualization · 2026-12-19

The primary view follows a program operation into the SoC and individual components. The 3D handset remains a peripheral view. The [first replay](../sim/flow/README.md) at `c2c98e1` traces a Linux host Bash pipe into two bare-metal S4 boards. It shows all three bytes of 你, two MMIO instruction paths, FIFO state and the reply. The first key to sender UART confirmation spans 15,882 simulated cycles. No guest OS or general program tracer is present.

Repeated capture produced identical JSON. Six negative controls and offline browser tests passed. The ordinary SoC lint and an uninstrumented S4 exchange passed. This change adds optional passive simulation taps. The full CPU, physical and S1–S4 suites were not rerun.

## Mobile SoC transition · 2026-12-15

The [project plan](../PLAN.md) now targets a RISC-V mobile communication device with a software-driven simulation. The selected communication sequence is text between two simulated devices, then voice and video. Hardware interfaces and bare-metal firmware come first. RTOS selection is deferred.

The selected hybrid memory architecture pairs on-chip SRAM for startup and real-time work with external RAM for applications and media. The design includes cache, boot ROM, an external memory controller, AXI4-Lite control and AXI4 DMA transfers. The agreed display target is portrait 240 × 320, RGB565, double buffering and 30 Hz in simulated time. The CPU draws pixels and a read-only DMA engine scans frames without a GPU. The agreed sizes are 128 KiB of on-chip SRAM, 8 MiB of external RAM and 8 KiB of boot ROM. SoC boot must check the firmware CRC32. Direct ELF startup remains available for CPU regression. The selected starting point is 32-bit AXI4 and separate 8 KiB two-way caches. Communication and system management details are deferred.

The [two-node prototype](../verification/soc/text_pair/README.md) uses two independent RTL CPUs and AXI4-Lite master bridges. Both firmwares run on their own simulated RAM. The link and peripheral slave are host models. The fixed message exchange works with split write channels and delayed responses. Disconnection and corruption suppress the reply. The separate [S4 implementation](../verification/soc/s4/README.md) uses two complete SoCs with independent ROM boot, caches, RAM, COMM FIFOs and interrupt handling. The terminal accepts UTF-8 lines. The firmware handles CRC, retransmission and duplicate suppression across link interruptions. Either board rebooting starts a new session using a shared simulator-supplied identifier. Integration with 3D displays and multimedia remains open. See the [SoC proposal](MOBILE_SOC.md).

[Fetch recovery](../experiments/soc-fetch-recovery-v1/README.md) at `8f73048` keeps old-path requests in order until their responses arrive and restricts CSR interrupt restoration to MRET. Both builds passed all 48 [pre-cache cases](../verification/soc/cache_preflight/README.md). At the nominal 10 ns operating point all 27 cycle counts, ROI profiles and memory audits match E. Physical timing and area have not been rerun for this revision.

[Device ordering](../experiments/soc-mmio-order-v1/README.md) at `48eb160` addresses the [original data-port hazard](evidence/soc-mmio-preflight/README.md) for the test window `0x40000000–0x40000fff`. Device reads wait in ROB-indexed slots and issue only with full head-tag authorization. Device stores use the existing head-store path. Narrow accesses and misaligned stores now trap before a transaction can reach this device. RAM retains speculative reads. Both builds passed the native ordering, fault and mixed-traffic tests. All ten [AXI4-Lite FIFO cases](../verification/soc/mmio_fifo/README.md) pass. At 10 ns core and memory, all 27 workload cycle counts, memory audits and profiles match the fetch-recovery parent. The two-node exchange takes 58 more ticks under normal timing and 80 more with stalls. Area and timing are unmeasured for this RTL.

The [S1 integration](../verification/soc/s1/README.md) implements the [device map](S1_INTERFACES.md) with TEST, UART, key input and prototype scanout. The core uses native ROM and SRAM, AXI4-Lite control and an uncached AXI4 path to host RAM. Direct and CRC-checked ROM startup exercise the same firmware. ROM handoff exposed a false BTB hit across addresses differing in bit 31. Commit `f6d4628` widens each of the 64 tags from 10 to 24 bits. Prior cycle, area and timing results do not cover this change. The integer issue study is deferred.

[S2](../sim/handset/README.md) connects the WebGL handset to the bare-metal counter. The browser can execute a functional RV32IM subset, replay the five captured RTL frames or interact with a local Verilator process. The [split cache experiment](../verification/soc/s2/README.md) adds an optional pair of 8 KiB caches. Bypass remains the default. At `d876fa3` FENCE.I also invalidates BTB entries to handle code replacement at the same PC. See the test scope before using the first-submission timing for comparisons.

[S3](../verification/soc/s3/README.md) adds a 64-bit machine timer, key and frame interrupts and a non-nested integer BSP. The ROB drains before an IRQ uses the oldest undispatched PC. A synchronous fault on an outstanding access takes precedence. ROM boot and interrupt handling pass with both cache settings. The full first-frame IRQ test uses caches enabled. The WebGL counter continues to poll. Physical timing, area and the full 27-workload suite have not been rerun for S3.

## Last CPU experiment

The branch `codex/lsu-e-incoming-head` evaluated E against the selected C parent at 100 MHz with fixed 10 ns memory service. E retires a successful, eligible head load on the incoming response edge. At `15f9ee3`, 26 of 27 workloads improve relative to C. CRC32 takes 3.431% longer. The full trace shows that the load-dependent XOR issues earlier while the multiply chain starts later. [E results and paired traces](evidence/lsu-e-incoming-head-v1/README.md) · [C response study](evidence/lsu-c-response-eligibility/README.md).

E reaches **1.092029× Embench and 1.130845× FP32** relative to the original AP5B baseline. Both 1.20× goals remain open. The common global-route flow fails FF hold by 4.83 ps. An additional reset buffer and full global reroute recover positive hold slack (+7.59 ps) at 100 MHz with area **0.991344×** baseline. This E-specific repair is tracked separately.

## Selected parent and comparison

C and D have completed full-core regression, the common 27-workload suite and the common ASAP7 global-route flow. Relative to the original baseline at 100 MHz, C reaches 1.079442× Embench and 1.111306× FP32. D reaches 1.080791× and 1.111253×. Both meet the standard-cell area target. The two performance targets remain open. [C workload results](evidence/lsu-c-head-v1/README.md) · [D workload results](evidence/lsu-d-head-store-v1/README.md).

C retires a successful registered external head-load response. D additionally offers an eligible head store on first AGU capture. The C/D review compares the worst paths of both implementations and measures each limiting register-to-port pair on both routed databases. [C/D physical review](evidence/lsu-c-head-v1/physical/README.md).

## Completed ROOM parent

The user selected the recommended [ROB-space guard](../experiments/lsu-rob-room-v1/README.md)
on November 16. The new candidate allows first-head load bypass only at registered
ROB occupancy ≤14/16; offered loads remain held regardless of later pressure.
ROB exports one Boolean through core wiring; no extra state or memory transaction
is added. Parent and candidate each pass 344 pin cases, with six actual RTL
negative controls. Clean full-core qualification and all27 pass at `3c87e71`:
18 directed, 18 Spike, 48 interface, 58 memory, 3,400 finite FMA, 3,629 workload
numerical values and unchanged per-PC retired work. All five pipeline stages
completed; the complete comparison independently revalidates after environment resume.

At nominal 100 MHz, Embench/FP32 are **1.076286× / 1.109010×** original baseline,
or **1.002181× / 1.019078×** A+B. Against A+B, 13 cases improve, 11 regress and
three tie. PID retains 7,238 cycles; FFT improves to 33,029; statemate falls to
2,628,051 but remains 0.526% slower than A+B. UD/GEMM/QRduino regress against
arbitration v1 while remaining faster than A+B. The [full result](LSU_ROB_ROOM_REVIEW.md)
preserves all cases. The common global-route flow qualifies 9.8 ns and 10 ns at TT/SS/FF. Standard-cell area is 21,498.75 µm² (0.973626× original). The full 27-workload replay favors 100 MHz at fixed 10 ns memory. Both 1.20× performance targets remain open. [Physical results and critical paths](LSU_ROB_ROOM_PHYSICAL.md).

## Previous arbitration v1 experiment

The user authorized [LSU arbitration](../experiments/lsu-load-arb-v1/README.md) on
2026-11-13. The first candidate allows one safe external load at initial head-store
marking, holds offered loads through backpressure, then restores store priority.
Parent/candidate each pass 140 pin-driven cases and three actual RTL negative
controls pass. Clean full-core qualification and all27 measurement now pass:
18 directed, 18 Spike, 48 interface, 58 memory, 3,400 finite FMA and 3,629
workload numerical outputs. All source stages retain clean `669c8ee`.

Nominal 100 MHz simulation ratios are Embench **1.070636×**, FP32 **1.101087×**
original baseline. Relative to A+B this is **0.996920× / 1.011798×**: ten cases
improve, fourteen regress, three tie. PID time falls 12.33%, but FFT increases
3.55% and statemate 7.33%. The [complete result](LSU_ARBITRATION_REVIEW.md)
retains all cases and exact wait-position deltas.

The [read-only regression diagnosis](LSU_ARBITRATION_DIAGNOSIS.md) now passes all
six observer on/off pairs, 5,504,081 raw cycles and identical ordered retired
instruction streams. Every bypassed head store changes from one to three cycles
mark-to-retirement; the extra FFT/statemate external reads are all accounted for
by increased cancelled reads. Most bypasses in those two cases occur at ROB 15/16.
The ROB-space experiment has now been selected and is tracked above; observational
guard coverage does not predict its final performance.

New timing/area qualification is unmeasured. For arbitration v1, only the A+B parent had physical results. The later ROB-space variant now has [its own critical paths](CRITICAL_PATHS.md). The candidate is
not promoted and the original baseline remains frozen.

## Completed A+B experiment

The user authorized the recommended independent [A+B experiment](../experiments/lsu-ab-v1/README.md)
on November 8. This branch implements response handoff plus head-store marking;
[functional qualification and all 27 common-clock workloads pass](LSU_AB_REVIEW.md).
At 100 MHz / 10 ns memory, Embench is 1.073943× and FP32 is 1.088248×;
3,629 numerical outputs and per-PC retired work match the baseline. A+B beats
B in all 27 cases, but five regress against A, including PID time +14.00%.
Independent AB physical qualification and both full operating points now pass.
Area is 21,663.036900 µm² (0.981066× original, 1.005456× same-flow baseline).
Actual 9,400 ps trials pass TT/SS/FF; adjacent 9,300 ps fails SS setup at −91.798569 ps.
At 9,400 ps, SS setup is +8.201440 ps and minimum FF hold is +17.579993 ps.
The full 9,400 ps replay yields 0.775970× / 0.740353× with fixed memory
sampled at 18.8 ns. Both sets remain below 1.20×; 100 MHz is the better tested point.

Read-only PID waveforms reproduce unchanged program output, memory and profiles.
Across 512 retired loop iterations, 510 steady intervals grow from 14 to 16 cycles:
earlier store eligibility wins the single data port over an otherwise eligible
next-iteration load. This adds 1,020 cycles, offset by six boundary cycles;
2,048 retired arithmetic operations per variant retain one-cycle heavy latency.
Selected raw signals for every ROI cycle and independent reanalysis are archived.

The separate read-only
integer DIV/REM diagnosis passes six on/off pairs and 48 instruction controls:
ordinary accepted-request-to-result latency is 33 cycles, without completion
arbitration waits. Early-result operands concentrate in ud, cubic and nettle-aes.
Neither a new baseline nor a divider RTL optimization has been selected.

The complete result, provenance, limitations and proposed next experiments are in
[the A+B review](LSU_AB_REVIEW.md); see the [current architecture map](ARCHITECTURE_MAP.md).
Bounded load/store arbitration has now been selected and is tracked above. C's
registered-load head lookahead and integer-divider RTL remain unselected.

## Comparison contract and verification

- General embedded: all Embench 19 programs, independently scored GM ≥1.20×.
- FP32: eight programs, four DSP/control and four matrix/ML, equal subgroup
  weights, independently scored GM ≥1.20×; `-ffp-contract=fast -fno-fast-math`.
- Cell area: ≤1.10× original baseline. Report the identical-flow baseline
  comparison separately because shared FPU mapping and hold repair changed the flow.
- Frozen baseline: 10,000 ps, 22,081.1184 µm², unchanged ELF bytes and fixed
  10,000 ps I response / I initiation interval / D response at every CPU clock.
- A+B functional qualification: 332 pin-driven passes across baseline/A/B/AB,
  three negative controls, 18 directed, 18 Spike, 48 asserted interface,
  58 memory controls and 3,400 finite FMA cases. Both full 27-case operating
  points independently check 3,629 numerical values and per-PC retired work.
- Shared FPU: reused complete two-state implementation equivalence after reset,
  with freshly checked module body, ABI, graph and lowering identities. This is
  separate from ISA/IEEE-754 conformance.
- Physical: ASAP7 TT construction, shared FPU, hold40, uniform ready guard,
  independent TT/SS/FF and actual adjacent-period failure, at global-route scope.

The restored FP, simulation and synthesis images match their original image IDs
and pass smoke checks. Eight historical cache files and the full checkout have
been restored; the disposable native container was removed after verified host
publication. The completion archive retains successful and failed environment
receipts separately. These operational failures are not counted as CPU results.

## Prior milestones

| Evidence | Scope and relationship to the current result |
| --- | --- |
| [Frozen post-LSU baseline](evidence/2026-10-18/post-lsu-baseline/README.md) | Original functional, physical and scoring reference; no A/B/C |
| [A common-flow completion](evidence/2026-11-05/optimization-135-A/README.md) | 1.045830× / 1.078255× at 100 MHz, 21,602.442420 µm², shortest tested qualified 9.4 ns |
| [B complete validation](LSU_B_COMPLETE_VALIDATION.md) | 1.029459× / 1.009599× at 100 MHz, 21,309.821820 µm², shortest tested qualified 9.6 ns |
| [Directions 1/3/5 study](OPTIMIZATION_135_STUDY.md) | Read-only FP scheduling/timing observations and isolated A common-flow completion |
| [November 6 bottleneck analysis](BOTTLENECK_ANALYSIS.md) | Historical B-based proposal; its A+B and read-only divider work were subsequently authorized and completed |
| [A+B functional and divider archive](evidence/2026-11-09/lsu-ab-functional/README.md) | Earlier functional milestone; not retroactively relabeled as physical completion |
| [A+B completion archive](evidence/2026-11-13/lsu-ab-complete/README.md) | Native checkpoints, independent corner/workload reviews, PID raw ROI signals and environment restoration |
| [Initial session handoff](SESSION_HANDOFF.md) | Historical environment bring-up and development checks, not the current qualification state |

Older A physical results used a different flow; compare candidates using the
common-flow records above. Failed experiments and historical archive contents
remain preserved. Both performance goals remain unmet.

## Current implementation drift

| Topic | Current finding | Follow-up |
| --- | --- | --- |
| LQ | 16 deferred device read slots. No general load queue | Review actual load tracking before queue/outstanding-request changes |
| Store queue | 16 local `sq_slot_t` entries; package proposal differs | Document and test allocation, forwarding, retirement and flush identities |
| PRF ports | Integer 4R/3W, FP 4R/2W; some constants still describe G0 | Reconcile configuration semantics in a separately reviewed code change |
| Frontend | Dynamic BTB/BHT, four tracked fetches, no RAS storage | Measure predictor/recovery behavior before optimization |
| Recovery | Branch redirect originates at retirement; ROB clears speculative entries | Validate current recovery instead of assuming the G0 reverse-walk proposal |
| ROB/trace | ROB stores result data; store-only memory payload; per-entry FP flags | Audit trace fidelity and verification boundaries |
| ISA/CSR profile | FENCE.I exists; implemented CSR list differs from G0 | Reconcile advertised extensions, machine subset, access legality and FP state |

## Open qualification work

1. **Architectural coverage:** provision fresh Sail 0.13.1 ACT4 generation. The
   existing configuration covers I/M/Zicsr/Zifencei/Zmmul; the historical 58-test
   set has no F coverage. Targeted regression passes do not establish full ISA
   or machine-mode conformance.
2. **Reference comparison:** the Spike comparison leaves `trap_cause` and
   `trap_tval` unset and normalizes dynamic counter reads. Full trap/CSR/FP-flag
   equivalence is not established by its current passes.
3. **Coverage plan:** complete reviewable ISA, rounding/flags/exceptional-FP,
   redirects, stale completions and ownership coverage, with focused formal
   obligations. The finite FMA suite does not cover all NaN/Inf behavior.
4. **AP5B verification infrastructure:** the C++ interface suite runs with
   assertions; the normal benchmark model does not. The timed SV testbench
   still needs a separately pinned capable simulator.
5. **Physical and power:** detailed routing and workload-switching-based
   power/energy comparisons remain separate milestones. Current results are
   global-route research estimates, with no tape-out claim.

## Legacy automation boundaries

`make signoff` remains a legacy regression/archive target; it is not the
completed dual-family experiment review:

- It requires fresh ACT4 generation and legacy benchmark/synthesis thresholds.
- Its differential acceptance allows at least 14 cases although 18 directed
  sources exist; its Embench path still uses a 14-workload subset.
- Its CoreMark/MHz ≥2.50 threshold is separate from the agreed planning goals.
  The fixed 26-iteration, declared-1-MHz reporting convention does not establish
  a ≥10-second run at an independently claimed ASIC frequency.
- Generic synthesis or a CI job summary does not establish physical closure.
  GitHub-hosted CI is optional remote automation; its current configuration was
  checked locally, not freshly executed as part of this completion.

These limitations remain explicit; no thresholds were relaxed to qualify A+B.
