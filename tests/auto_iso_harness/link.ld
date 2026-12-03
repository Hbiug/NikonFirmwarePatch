/* Auto ISO harness (h5): stock routines and stock continuations the tested code reaches are stubs at their real addresses. */
ENTRY(_start)
PHDRS { low PT_LOAD; p_dial PT_LOAD; p_state PT_LOAD; p_color PT_LOAD; p_iso PT_LOAD; p_get PT_LOAD; p_set PT_LOAD; }
SECTIONS {
  . = 0x40000000;
  .text   : { *(.text.start) *(.text*) } :low
  .rodata : { *(.rodata*) }
  . = 0x40100000;
  .data   : { *(.data*) }
  .bss    : { *(.bss*) *(COMMON) }
  .s_color 0x4041F470 : { *(.s_color) } :p_color
  .s_state 0x40424D2C : { *(.s_state) } :p_state
  .s_iso   0x40424D58 : { *(.s_iso) } :p_iso
  .s_dial  0x40D46550 : { *(.s_dial) } :p_dial
  .s_get   0x41012C84 : { *(.s_get) } :p_get
  .s_set   0x410D61D0 : { *(.s_set) } :p_set
  /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) }
}
