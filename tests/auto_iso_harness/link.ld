/* Auto ISO harness: stock routines and stock continuations the tested code reaches are stubs at their real addresses. */
ENTRY(_start)
PHDRS { low PT_LOAD; p_ec PT_LOAD; p_exit PT_LOAD; p_press PT_LOAD; p_rel PT_LOAD; p_tab PT_LOAD; p_sets PT_LOAD;
        p_get PT_LOAD; p_set PT_LOAD; p_dial PT_LOAD; }
SECTIONS {
  . = 0x40000000;
  .text   : { *(.text.start) *(.text*) } :low
  .rodata : { *(.rodata*) }
  . = 0x40100000;
  .data   : { *(.data*) }
  .bss    : { *(.bss*) *(COMMON) }
  .s_ec    0x40D2F098 : { *(.s_ec) } :p_ec
  .s_exit  0x40D2F938 : { *(.s_exit) } :p_exit
  .s_press 0x40D4CD18 : { *(.s_press) } :p_press
  .s_rel   0x40D4CDE4 : { *(.s_rel) } :p_rel
  .s_dial  0x40D46550 : { *(.s_dial) } :p_dial
  .s_tab   0x40D4E26C : { *(.s_tab) } :p_tab
  .s_sets  0x40D52770 : { *(.s_sets) } :p_sets
  .s_get   0x41012C84 : { *(.s_get) } :p_get
  .s_set   0x410D61D0 : { *(.s_set) } :p_set
  /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) }
}
