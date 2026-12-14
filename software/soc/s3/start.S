#include "s1.h"
.section .text.init,"ax",@progbits
.global _start
_start:
    li sp, S1_STACK_TOP
    csrci mstatus, 8
    csrw mie, zero
    la t0, trap_entry
    csrw mtvec, t0
    la t0, __bss_start
    la t1, __bss_end
1:  bgeu t0, t1, 2f
    sw zero, 0(t0)
    addi t0, t0, 4
    j 1b
2:  call main
3:  j 3b

// Integer-only, non-nested machine handlers. Preserve every writable GPR.
// x2 is restored by the inverse stack adjustment. Keep 16-byte alignment.
.balign 4
trap_entry:
    addi sp, sp, -128
    .irp n,1,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31
    sw x\n, (4*\n)(sp)
    .endr
    csrr a0, mcause
    csrr a1, mepc
    csrr a2, mtval
    call bsp_trap
    csrw mepc, a0
    .irp n,1,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31
    lw x\n, (4*\n)(sp)
    .endr
    addi sp, sp, 128
    mret
