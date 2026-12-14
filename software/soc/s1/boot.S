#include "s1.h"
.section .text.init
.global _start
_start:
    li sp, S1_STACK_TOP
    # Last 24 bytes of the host-loaded ROM contain the image descriptor.
    li t0, S1_ROM_END - 24
    lw t1, 0(t0)
    li t2, 0x314d5652
    bne t1, t2, bad_header
    lw a0, 4(t0)       # destination
    lw a1, 8(t0)       # declared payload bytes
    lw a2, 12(t0)      # entry
    lw a3, 16(t0)      # expected CRC32
    lw a4, 20(t0)      # actual bytes provided independently by host
    bne a1, a4, bad_length
    li t1, 4
    bltu a1, t1, bad_length
    li t1, S1_APP_BASE
    bltu a0, t1, bad_range
    li t1, S1_APP_END
    bgeu a0, t1, bad_range
    sub t1, t1, a0
    bltu t1, a1, bad_range
    or t1, a0, a2
    andi t1, t1, 3
    bnez t1, bad_entry
    bltu a2, a0, bad_entry
    sub t1, a2, a0
    addi t2, a1, -4
    bltu t2, t1, bad_entry

    # CRC-32/ISO-HDLC over the exact payload, reflected polynomial.
    li t0, -1
    li t1, 0xedb88320
byte_loop:
    lbu t2, 0(a0)
    xor t0, t0, t2
    li t3, 8
bit_loop:
    andi t4, t0, 1
    neg t4, t4
    and t4, t4, t1
    srli t0, t0, 1
    xor t0, t0, t4
    addi t3, t3, -1
    bnez t3, bit_loop
    addi a0, a0, 1
    addi a1, a1, -1
    bnez a1, byte_loop
    not t0, t0
    bne t0, a3, bad_crc
    jr a2

.org S1_MTVEC
early_trap:
    li a0, 6
    j report
bad_header:
    li a0, 1
    j report
bad_length:
    li a0, 2
    j report
bad_range:
    li a0, 3
    j report
bad_entry:
    li a0, 4
    j report
bad_crc:
    li a0, 5
report:
    li t0, 0x80000100
    or t0, t0, a0
    li t1, S1_TEST_RESULT
    sw t0, 0(t1)
1:  j 1b
