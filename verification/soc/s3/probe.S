#include "s1.h"
.text
.global priority_probe, resume_probe
priority_probe:
    li a0, 17
    li t0, 23
    li t6, 31
    csrsi mstatus, 8
resume_probe:
    add a0, a0, t0
    add a0, a0, t6
    ret

.global fault_probe, fault_load
fault_probe:
    li t0, S1_IRQ_CLEAR
fault_load:
    lw zero, 0(t0)
    ret
