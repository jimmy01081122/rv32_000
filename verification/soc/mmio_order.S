/* Synthetic address only. The existing testbench has no peripheral here. */
.file "mmio_order.S"
.section .text.init
.globl _start
_start:
    li      t0, 0x40000000
    li      t1, 17
    li      t2, 3
    divu    t3, t1, t2
    /* Keep the branch unresolved while the independent access can issue. */
#ifdef SQUASH
    bnez    t3, done
#else
    beqz    t3, done
#endif
access:
#ifdef STORE
    sw      t1, 0(t0)
#else
    lw      t4, 0(t0)
#endif
done:
    li      t5, 0x10000000
    sw      zero, 4(t5)
    wfi
1:  j       1b
