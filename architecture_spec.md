# RV32 OoO architecture: implementation and requirements

CPU inventory updated 2026-12-14. See [E](docs/evidence/lsu-e-incoming-head-v1/README.md) for the current load response path and measured CPU scope. The [SoC proposal](docs/MOBILE_SOC.md) records integration work separately. The [A+B architecture map](docs/ARCHITECTURE_MAP.md) covers an earlier CPU revision.

This document distinguishes observed RTL structure from required architectural
behavior. Describing an implementation does not certify its correctness.
The [project plan](PLAN.md) governs scope and change decisions;
[current status](docs/STATUS.md) records evidence and gaps.
The [G0 contract](docs/archive/g0/architecture_spec.md) retains earlier design
intent and section numbers used in legacy RTL comments.

## Architectural scope

- Target: RV32IMF + Zicsr, little endian, bare metal, machine-mode subset.
- One-wide fetch, decode, rename, dispatch and retirement; scalar out-of-order issue.
- Integer and FP execution may overlap; retirement IPC is bounded by one.
- 32 integer and 32 FP architectural registers; integer x0 reads zero.
- Synchronous active-high reset. The default core starts at `0x80000000`.
  The SoC ROM boot profile sets reset PC to zero and mtvec to `0x100`.
- Machine timer and external interrupt inputs are synchronous levels.
  The [SoC wrapper](rtl/soc/rv32_s1_soc.sv) provides optional split caches.
- Compressed, atomic and vector instructions, MMU and debug module remain outside this inventory.
- `FENCE.I` decode and retirement redirect logic exist and the ACT4 configuration
  includes Zifencei. Full profile reconciliation remains open; its presence does
  not establish complete machine-mode or advertised-extension conformance.

The reference ISA revision retained from G0 is
[RISC-V 20260120](https://docs.riscv.org/reference/isa/v20260120/unpriv/unpriv-index.html).
Instruction semantics, exception priority, FP rounding and flags must be checked
against the pinned specifications. Existing RTL behavior that disagrees with
them is a qualification issue, not an implicit specification change.

## Implemented structures

| Structure | Observed configuration | Source |
| --- | --- | --- |
| ROB | 16 slots; 12-bit sequence + 4-bit index | [parameters](rtl/pkg/rv32_ooo_params.sv), [ROB](rtl/rob/rv32_ooo_rob.sv) |
| Integer / FP PRF | 48 × 32 bits each | [integer PRF](rtl/rename/rv32_ooo_int_prf.sv), [FP PRF](rtl/rename/rv32_ooo_fp_prf.sv) |
| Actual PRF port interfaces | Integer 4R/3W; FP 4R/2W | PRF modules and [core wiring](rtl/core/rv32_ooo_core.sv) |
| Integer / FP IQ | 8 / 4 slots | [integer IQ](rtl/issue/rv32_ooo_int_iq.sv), [FP IQ](rtl/issue/rv32_ooo_fp_iq.sv) |
| Instruction FIFO / request tracking | 8 / 4 entries | [frontend](rtl/frontend/rv32_ooo_frontend.sv) |
| Predictor | 64-entry direct-mapped BTB, 64-entry two-bit BHT; no RAS storage | frontend |
| Store queue | 16 `sq_slot_t` slots | [LSU](rtl/lsu/rv32_ooo_lsu.sv) |
| Load tracking | One in-flight record, one response buffer and 16 deferred device read slots | LSU |
| External data transactions | `MAX_DMEM_OUTSTANDING=1` | parameters and LSU |

Important parameter/implementation differences:

- `LQ_ENTRIES=16` and `lq_entry_t` exist, but no general load queue is instantiated.
  Rename's LQ/SQ tag fields are zeroed; the LSU tracks stores using its local slots
  and ROB identities. These fields are not evidence of working generation-tagged queues.
- `INT_PRF_READ_PORTS=3`, `INT_PRF_WRITE_PORTS=1` and
  `FP_PRF_WRITE_PORTS=1` are legacy constants; the modules expose the ports above.
  Changing those constants alone will not reconfigure the PRFs.
- `rob_entry_t` contains `result_data`, used for commit trace output. The old
  statement that the ROB contains no result data does not describe this RTL.

## Execution and recovery

Integer issue passes through the core's elastic EX0 register. The integer execution
cluster dispatches ALU/branch/CSR, pipelined multiply, iterative divide and LSU
address generation. The FP cluster has separate simple, arithmetic and iterative
divide/square-root units, with completion arbitration in the core.

Branch outcomes are recorded in the ROB. The current recovery request is generated
when a mispredicted branch reaches retirement, and the ROB clears speculative
entries. It does not implement the G0 proposal of immediate execution-stage
redirect followed by a reverse ROB walk. Core redirect priority is trap, then
MRET/FENCE.I, then retired branch misprediction, beneath reset.
The ROB shares recovery signalling between MRET and FENCE.I. Only a retiring
MRET can restore CSR interrupt state. FENCE.I redirects to PC + 4, invalidates
BTB entries and invalidates the optional SoC I-cache.

An enabled [machine interrupt](verification/soc/s3/README.md) blocks new ROB
allocations. Earlier instructions may still retire, redirect or fault. Once
the ROB is empty and decode has a valid PC, the core samples the enabled
levels again and saves that undispatched PC in mepc. An external interrupt
takes priority over a simultaneous timer interrupt. Trap entry saves MIE in
MPIE and clears MIE. Progress requires fetch and memory service.

Register-renaming ownership, full ROB tag matching, stale-completion rejection,
precise retirement and wrong-path isolation remain required behaviors. Each
must have directed/random/assertion evidence before architectural qualification.

## Memory interface and ordering

Actual ports are defined by [rv32_ooo_core](rtl/core/rv32_ooo_core.sv):

| Channel | Payload |
| --- | --- |
| Instruction request | `imem_req_addr` |
| Instruction response | `imem_rsp_rdata`, `imem_rsp_error` |
| Data request | `dmem_req_addr`, `dmem_req_wdata`, `dmem_req_byte_en`, `dmem_req_wen` |
| Data response | `dmem_rsp_rdata`, `dmem_rsp_error` |

Each channel has valid/ready handshaking. The environment contract is one ordered
response per accepted request; redirects do not cancel accepted bus transactions.
The frontend tracks up to four instruction requests. After a redirect, accepted
requests keep their FIFO positions but lose their live bits. A simultaneous
response is consumed, and a simultaneous request occupies a dead slot. An
unaccepted offer keeps its valid bit and address through backpressure. If
redirected, it must still handshake without advancing the new PC. Old responses,
including instruction faults, release slots without entering decode. The native
port assumes at least one cycle of response latency and a joint reset with the
memory adapter. See the [fetch regressions](verification/soc/cache_preflight/README.md).

The data port admits one external transaction. A successful buffered RAM
response may hand off to a new RAM request in the same cycle. A faulting or
unconsumed response blocks new requests. The [E implementation](experiments/lsu-e-incoming-head-v1/README.md)
can retire a successful authorized load on the incoming response edge.
Buffered completion remains available when that path is busy.

Ordinary loads may issue speculatively and forward from a covering older
store. Unresolved or partially overlapping older stores block them. A new
eligible RAM read can bypass a store on the first head-store marking cycle
if at least two ROB slots are free. A held RAM request retains ownership
through backpressure until acceptance or recovery.

The [prototype device window](experiments/soc-mmio-order-v1/README.md) covers
`0x40000000` through `0x40000fff` on the data port. It accepts naturally
aligned words only. A narrow access raises load/store access fault (5/7).
Misalignment takes precedence (4/6). A local fault produces no external
request. The SQ reports local store faults to the ROB through the LSU
completion bus and withholds the retirement acknowledgement.

A valid device load leaves EX0 when captured in the slot indexed by its ROB
index. Each slot holds the full ROB tag, word offset and destination. Only
the valid, incomplete and exception-free head load with an exact tag match
may request a read. There is no store forwarding for these reads. A held
RAM offer, active transaction or buffered response must drain first.
Acceptance transfers the slot to the normal in-flight record. Recovery
clears unissued slots. Synchronous exceptions use the ROB head. Interrupts wait for an empty ROB.

Stores require ROB-head authorization. The external response acknowledges
a successful store. A failed response delivers the precise access exception
through the response buffer. `mtval` preserves the original byte address.
The device model defines what an accepted transaction does on error. The
CPU cannot undo the transaction. The [SoC register map](docs/S1_INTERFACES.md)
defines the device page and fetch restrictions. Draining the ROB before
interrupt entry lets an older device access complete or fault exactly once.

The default simulation model updates memory on accepted stores. Optional ready
throttling and one-shot address-selected load/store faults support the
[interface checks](docs/LSU_INTERFACE_FIX.md); injected failed writes do not update
RAM. The historical write-before-error harness is replayed separately. The CPU
does not undo an externally completed write. Data latency parameters describe the
C++ model, not a measured SRAM or interconnect.

## CSR and floating-point qualification

The [CSR module](rtl/csr/rv32_ooo_csr.sv) currently decodes:

- `fflags`, `frm`, `fcsr`;
- `mstatus`, `misa`, `mie`, `mip` (timer and external bits only), `mtvec`, `mscratch`, `mepc`, `mcause`, `mtval`;
- `mcycle/mcycleh`, `minstret/minstreth` and the corresponding cycle/instret aliases.

The broader G0 CSR table is not an implemented-support list. CSR access legality,
WARL/read-only behavior, FP enable/dirty-state handling and counter aliases require
profile reconciliation and verification. Target requirements include all RV32F
operations, rounding modes, exceptional values, accrued flags and single-rounding
FMA behavior. Existing FP smoke programs and the non-F ACT4 set do not establish
those requirements.

## Verification and measurement requirements

- Architectural tests, commit-trace comparison, hazard tests, assertions and
  focused formal properties have complementary roles; workload scores do not
  replace functional verification.
- No wrong-path instruction may retire or commit memory/CSR/FP side effects.
- Results must preserve integer x0, register-domain ownership, ROB identity and
  memory ordering, including redirects and delayed responses.
- General embedded and FP32 performance are separate, equally important goals;
  candidate workloads and targets are in [WORKLOADS.md](docs/WORKLOADS.md).
- The source SHA, tool versions, memory model, compiler and measurement interval
  accompany every performance result. Generic synthesis cell counts are not
  technology-mapped area or physical timing results.
- Physical research results must state library/corner, constraints, implementation
  stage, parasitic model, timing groups, storage and debug boundaries. See
  [the ASAP7 status](physical/asap7/README.md).

ISA/profile, retirement, exception, memory-ordering, rename ownership, tag/flush,
protocol and PPA-boundary changes require a reviewed proposal under the project
plan. This documentation update does not modify any of those RTL behaviors.
