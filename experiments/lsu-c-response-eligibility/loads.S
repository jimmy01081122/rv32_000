/* Signed and unsigned subwords, f0, and an integer load to x0. */
.section .text.init
.global _start
_start:
    li t0, 0x6000
    csrs mstatus, t0
    la t0, word
    lb t1, 0(t0)
    li t2, -128
    bne t1, t2, fail
    lbu t1, 1(t0)
    li t2, 254
    bne t1, t2, fail
    lh t1, 2(t0)
    li t2, -32767
    bne t1, t2, fail
    lhu t1, 2(t0)
    li t2, 32769
    bne t1, t2, fail
    flw f0, 0(t0)
    fmv.x.w t1, f0
    li t2, 0x8001fe80
    bne t1, t2, fail
    lw zero, 0(t0)
    li a0, 0
    j done
fail:
    li a0, 1
done:
    li t0, 0x10000004
    sw a0, 0(t0)
1:  j 1b

.section .rodata
.balign 4
word: .word 0x8001fe80
