/* Test-only FIFO. Reads pop the front, writes append to the back. */
.file "probe.S"
.section .text
.globl _start
_start:
#ifdef RAM
    li t0, 0x80000000
#else
    li t0, 0x40000000
#endif
    li t1, 17
    li t2, 3
    divu t3, t1, t2
#if defined(FORWARD)
    li t4, 99
    sw t4, 0(t0)
    lw a0, 0(t0)
#elif defined(REORDER)
    /* Both reads use the same address. Only the older one waits for DIVU. */
    addi t3, t3, -5
    add t3, t3, t0
    lw t4, 0(t3)
    lw a0, 0(t0)
#elif defined(RAM)
    /* No control dependency. The data may be fetched while DIVU runs. */
    lw a0, 0(t0)
#else
#ifdef SQUASH
    bnez t3, done
#else
    beqz t3, done
#endif
    lw t4, 0(t0)
done:
    fence iorw, iorw
    lw a0, 0(t0)
#endif
    li t5, 0x10000000
    sw a0, 4(t5)
    wfi
1:  j 1b
