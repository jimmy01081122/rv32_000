/* Bare-metal transport probe. RX slots are immutable after publication.
 * Each word is zero when empty or 0x100 | byte. No read consumes a byte.
 * The receiver advances a private cursor. Each direction sends one message.
 */
.file "node.S"
.section .text.init
.globl _start
_start:
    li s0, 0x40000000       /* TX, one low byte per 32-bit store */
    li s1, 0x10000000       /* test console and exit */
#ifdef NODE_A
    la a0, question
    call send
    la a0, reply
    call receive
#else
    la a0, question
    call receive
    la a0, reply
    call send
#endif
    sw zero, 4(s1)
1:  j 1b

send:
    lbu t0, 0(a0)
    sw t0, 0(s0)
    addi a0, a0, 1
    bnez t0, send
    ret

receive:
    addi t1, s0, 0x100
next:
    lbu t2, 0(a0)
poll:
    lw t3, 0(t1)
    beqz t3, poll
    andi t3, t3, 255
    bne t3, t2, bad
    beqz t3, complete
    sw t3, 0(s1)
    addi t1, t1, 4
    addi a0, a0, 1
    j next
complete:
    ret
bad:
    li t4, 1
    sw t4, 4(s1)
2:  j 2b

.section .rodata
question: .asciz "A: Hello B!"
reply:    .asciz "B: Hello A!"
