#include "s1.h"
.section .text.init
.global _start
_start:
    li sp, S1_STACK_TOP
    li s0, S1_INPUT_BASE
    li s1, S1_DISPLAY_BASE
    li s2, 0
    li s3, 0
    li a0, S1_FRAME_BASE
    li a1, 0x7b6f          # 3x5 digit zero, low bit first
    call draw
    sw zero, 4(s1)
poll:
    lw t0, 4(s0)
    beqz t0, poll
    lw t1, 4(s0)
    bne t1, t0, fail
    li t1, 1
    sw t1, 8(s0)
    srli t0, t0, 28
    li t1, 9
    bne t0, t1, release
    addi s2, s2, 1
    j check
release:
    li t1, 10
    bne t0, t1, fail
    addi s3, s3, 1
check:
    beqz s2, poll
    beqz s3, poll
    li t1, 1
    bne s2, t1, fail
    bne s3, t1, fail
    li a0, S1_FRAME_BASE + 153600
    li a1, 0x749a          # 3x5 digit one
    call draw
    li t1, 1
    sw t1, 4(s1)
wait_flip:
    lw t0, 0(s1)
    andi t1, t0, 24
    bnez t1, fail
    li t1, 3
    bne t0, t1, wait_flip
    li t0, 0x80000000
    j done
fail:
    li t0, 0x80000001
done:
    li t1, S1_TEST_RESULT
    sw t0, 0(t1)
1:  j 1b
# The host supplies cleared RAM. Draw the changed rectangle with halfword stores.
draw:
    li t0, 5
row:
    li t1, 3
col:
    andi t2, a1, 1
    neg t2, t2
    sh t2, 0(a0)
    srli a1, a1, 1
    addi a0, a0, 2
    addi t1, t1, -1
    bnez t1, col
    addi a0, a0, 474
    addi t0, t0, -1
    bnez t0, row
    ret
