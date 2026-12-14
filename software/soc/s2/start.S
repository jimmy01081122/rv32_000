#include "s1.h"
.section .text.init
.global _start
_start:
    li sp, S1_STACK_TOP
    call main
1:  j 1b
