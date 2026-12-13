.file "fault.S"
/* A fault must discard both younger device operations. Resume with a fresh
 * device access at the end of the test page to check tag reuse and address. */
.section .text.init
.globl _start
_start:
    li t0, 0x6000
    csrs mstatus, t0
    la t0, handler
    csrw mtvec, t0
    li s0, ADDRESS
    li s1, 0x40000000
    li s2, 0x40000ffc
    li s3, 0x54321
    fmv.w.x ft0, s3
    li s4, 0
    li a0, 1
    la t0, resume
    la t1, fault_pc
    li t2, CAUSE
fault_pc:
    ACCESS
younger_read:
    lw s4, 0(s1)
younger_write:
    sw s3, 4(s1)
    j finish
handler:
    csrr t3, mcause
    bne t3, t2, finish
    csrr t3, mepc
    bne t3, t1, finish
    csrr t3, mtval
    bne t3, s0, finish
    csrw mepc, t0
    mret
resume:
    bnez s4, finish
    li t3, 0x54321
    bne s3, t3, finish
    fmv.x.w t4, ft0
    bne t4, t3, finish
    lw zero, 0(s2)
    li a0, 0
finish:
    li t6, 0x10000004
    sw a0, 0(t6)
    wfi
1:  j 1b
