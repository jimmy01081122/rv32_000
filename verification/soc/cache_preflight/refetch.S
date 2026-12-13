/* Overwrite a prefetched failure instruction with addi a0,zero,0.
 * FENCE.I must restart at the next PC and observe the store. */
.section .text
.globl _start
_start:
    li t3, 0x10000004
    li a0, 2
    la t0, patched
    li t1, 0x00000513
    sw t1, 0(t0)
    fence.i
patched:
    li a0, 1
    sw a0, 0(t3)
    .rept 64
    nop
    .endr
