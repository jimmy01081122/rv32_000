#include "s1.h"
.section .text.init
.global _start
_start:
    li sp, S1_STACK_TOP
    li s0, S1_TEST_BASE
    li s1, S1_UART_BASE
    la t0, trap
    csrw mtvec, t0
    li t0, S1_TEST_ID_RESET
    lw t1, 0(s0)
    bne t0, t1, fail
    sw t0, 4(s0)
    lw t1, 4(s0)
    bne t0, t1, fail
    sw t0, -4(sp)
    lw t1, -4(sp)
    bne t0, t1, fail
    li s2, 0
    # Each error must reach the intended instruction and preserve mtval.
    li s3, 5
    li s4, S1_MMIO_BASE
    la s5, bad_read
    la s6, after_read
bad_read:
    lw zero, 0(s4)
    j fail
after_read:
    li s3, 7
    li s4, S1_TEST_ID
    la s5, bad_write
    la s6, after_write
bad_write:
    sw zero, 0(s4)
    j fail
after_write:
    li s3, 1
    li s4, S1_UART_STATUS
    mv s5, s4
    la s6, after_jump
    jr s4
after_jump:
    li t0, 3
    bne s2, t0, fail
    la t2, message
next:
    lbu t3, 0(t2)
    beqz t3, drain
wait_tx:
    lw t1, 0(s1)
    andi t1, t1, 2
    beqz t1, wait_tx
    sw t3, 4(s1)
    addi t2, t2, 1
    j next
drain:
    lw t1, 0(s1)
    andi t1, t1, 8
    beqz t1, drain
    li t0, 0x80000000
    j finish
trap:
    csrr t0, mcause
    bne t0, s3, fail
    csrr t0, mtval
    bne t0, s4, fail
    csrr t0, mepc
    bne t0, s5, fail
    addi s2, s2, 1
    csrw mepc, s6
    mret
fail:
    li t0, 0x80000001
finish:
    sw t0, 8(s0)
1:  j 1b
message:
    .asciz "RV32 mobile SoC ready\n"
.balign 4
