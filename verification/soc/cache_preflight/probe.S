/* Native core pre-cache diagnostic. SIM_EXIT must receive zero. */
.section .text
.globl _start
_start:
    li t3, 0x10000004
#ifdef REDIRECT
    li a0, 0
    beq zero, zero, target
    /* Each discarded instruction leaves a distinct signature. */
    .irp n,1,2,3,4,5,6,7,8
    li a0, \n
    .endr
target:
    addi a0, a0, 1
    addi a0, a0, -1
#else
    csrr t0, mstatus
#ifdef FENCE_I
    fence.i
#else
    fence
#endif
    csrr t1, mstatus
    xor a0, t0, t1
    andi a0, a0, 0x88  /* MIE and MPIE must be unchanged */
#endif
    sw a0, 0(t3)
    /* Keep the 50-cycle simulator drain inside harmless mapped code. */
    .rept 64
    nop
    .endr
