OUTPUT_ARCH("riscv")
ENTRY(_start)
PHDRS { app PT_LOAD FLAGS(5); }
SECTIONS {
    . = 0x80000000;
    .text : { *(.text.init) *(.text .text.*) *(.rodata .rodata.*) } :app
    .data : { *(.data .data.* .sdata .sdata.*) }
    ASSERT(SIZEOF(.data) == 0, "no initialized writable globals in ROM loader")
    ASSERT(. <= 0x80100000, "image exceeds APP")
    .bss 0x20000000 (NOLOAD) : {
        __bss_start = .;
        *(.bss .bss.* .sbss .sbss.* COMMON)
        . = ALIGN(4);
        __bss_end = .;
    } :NONE
    ASSERT(. <= 0x2001C000, "reserve at least 16 KiB of SRAM for stack")
}
