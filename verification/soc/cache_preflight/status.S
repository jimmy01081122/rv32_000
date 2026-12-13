/* Check every combination of MIE/MPIE, both before and after recovery.
 * All operations accumulate a nonzero difference in a0 on failure. */
.section .text
.globl _start
_start:
    li t3, 0x10000004
    li a0, 0
    .irp bits,0,8,128,136
    li t0, 0x1800 + \bits
    csrw mstatus, t0
    csrr t1, mstatus
    xor t1, t1, t0
    or a0, a0, t1
#ifdef RETURN
    la t2, resume_\bits
    csrw mepc, t2
    mret
    ori a0, a0, 1
resume_\bits:
    li t0, 0x1880 + ((\bits & 128) >> 4)
#else
    fence.i
#endif
    csrr t1, mstatus
    xor t1, t1, t0
    or a0, a0, t1
    .endr
    snez a0, a0
    sw a0, 0(t3)
    .rept 64
    nop
    .endr
