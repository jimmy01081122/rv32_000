OUTPUT_ARCH("riscv")
ENTRY(_start)
SECTIONS {
    . = 0x80000000;
    .text : { *(.text.init) *(.text .text.*) *(.rodata .rodata.*) }
    .data : { *(.data .data.* .sdata .sdata.*) }
    .bss : { *(.bss .bss.* .sbss .sbss.*) }
    ASSERT(SIZEOF(.data) == 0 && SIZEOF(.bss) == 0, "S2 startup requires no writable globals")
    ASSERT(. <= 0x80100000, "image exceeds APP")
}
