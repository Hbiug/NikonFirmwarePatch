/* Bank carry harness (i2): the stock item copy 0x410161F0 and slot lookup 0x410157E0 are stubs at their real 3.11
   addresses. */
ENTRY(_start)
PHDRS { low PT_LOAD; p_slot PT_LOAD; p_icopy PT_LOAD; }
SECTIONS {
  . = 0x40000000;
  .text   : { *(.text.start) *(.text*) } :low
  .rodata : { *(.rodata*) }
  . = 0x40100000;
  .data   : { *(.data*) }
  .bss    : { *(.bss*) *(COMMON) }
  .s_slot     0x410157E0 : { *(.s_slot) } :p_slot
  .s_icopy    0x410161F0 : { *(.s_icopy) } :p_icopy
  /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) }
}
