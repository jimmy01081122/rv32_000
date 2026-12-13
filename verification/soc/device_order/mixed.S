.file "mixed.S"
/* Distinct word offsets expose reordering even though the native model returns
 * zero for device reads. Every live device store has a unique loop payload. */
.section .text.init
.globl _start
_start:
    li t0, 0x6000
    csrs mstatus, t0
    li s0, 0x40000000
    li s1, 0x80010000
    li s2, 256
    li s3, 1
    li s4, 3
    li a0, 1
loop:
    /* The earlier read depends on DIVU. The independent one can park first. */
    divu t0, s3, s4
    sub t1, t0, t0
    add t1, t1, s0
    lw t2, 0(t1)
    lw zero, 4(s0)
    lw t3, 0(s1)
    bnez t2, finish
    bnez t3, finish
    fmv.w.x ft1, s3
    fsw ft1, 8(s0)
    flw ft1, 8(s0)
    fmv.x.w t4, ft1
    bnez t4, finish
    sw s3, 12(s0)
    fence iorw, iorw
    divu t0, s3, s3
    bnez t0, continue_loop
    lw t5, 16(s0)
    sw s3, 20(s0)
    j finish
continue_loop:
    addi s3, s3, 1
    addi s2, s2, -1
    bnez s2, loop
    li a0, 0
finish:
    li t6, 0x10000004
    sw a0, 0(t6)
    wfi
1:  j 1b
