#include "s1.h"
.section .text.init
.globl _start
_start:
    li sp, S1_STACK_TOP
    li s0, S1_TEST_RESULT
    li s1, S1_DATA_BASE
    li t2, 0x11223344
    sw t2, 0(s1)
    fence rw,rw
    lw t0, 0(s1)
    bne t2, t0, fail
    li t2, 0xabcdef
    sh t2, 2(s1)
    fence rw,rw
    lw t0, 0(s1)
    li t2, 0xcdef3344
    bne t0, t2, fail

    # This read must use a single beat even when D-cache is enabled.
    li s2, S1_FRAME_BASE
    sw t2, 0(s2)
    fence rw,rw
    lw t0, 0(s2)
    bne t0, t2, fail

    # Prime the I line and the D line before changing the same APP word.
    call patched
    li t0, 1
    bne t0, a0, fail
    la t1, patched
    lw t2, 0(t1)
    li t3, 0x0080006f
    bne t2, t3, fail
    li t3, 0x00200513
    sw t3, 0(t1)
    fence rw,rw
    lw t2, 0(t1)
    bne t2, t3, fail
    fence.i
    call patched
    li t0, 2
    bne t0, a0, fail
    li t0, 0x80000000
    j finish
fail:
    li t0, 0x80000001
finish:
    sw t0, 0(s0)
    fence rw,rw
1:  j 1b
.balign 32
patched:
    j original
    ret
original:
    li a0, 1
    ret
