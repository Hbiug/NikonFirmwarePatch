/* Daily folder harness (h7): stock routines the tested code calls, the storage loop continuation 0x408642D8 and the
   stock clock-set handler 0x40CC8040 are stubs at their real 3.11 addresses. */
ENTRY(_start)
PHDRS { low PT_LOAD; p_redraw PT_LOAD; p_text PT_LOAD; p_content PT_LOAD; p_child PT_LOAD; p_refresh PT_LOAD; p_new PT_LOAD; p_can PT_LOAD; p_sref PT_LOAD; p_room PT_LOAD; p_clock PT_LOAD; p_cb PT_LOAD; p_cc0 PT_LOAD; p_cc1 PT_LOAD; p_dt PT_LOAD; p_get PT_LOAD; p_set PT_LOAD; p_icopy PT_LOAD; p_slot PT_LOAD; p_nbody PT_LOAD; p_tick PT_LOAD; }
SECTIONS {
  . = 0x40000000;
  .text   : { *(.text.start) *(.text*) } :low
  .rodata : { *(.rodata*) }
  . = 0x40100000;
  .data   : { *(.data*) }
  .bss    : { *(.bss*) *(COMMON) }
  .s_redraw   0x403B26C0 : { *(.s_redraw) } :p_redraw
  .s_text     0x403F2920 : { *(.s_text) } :p_text
  .s_content  0x403F645C : { *(.s_content) } :p_content
  .s_child    0x4050A6F0 : { *(.s_child) } :p_child
  .s_refresh  0x40602C94 : { *(.s_refresh) } :p_refresh
  .s_sref     0x408643D4 : { *(.s_sref) } :p_sref
  .s_cb       0x408641D8 : { *(.s_cb) } :p_cb
  .s_new      0x40869F64 : { *(.s_new) } :p_new
  .s_cc0      0x4086AAE0 : { *(.s_cc0) } :p_cc0
  .s_cc1      0x4086AAF8 : { *(.s_cc1) } :p_cc1
  .s_can      0x4086A048 : { *(.s_can) } :p_can
  .s_room     0x408642D8 : { *(.s_room) } :p_room
  .s_dt       0x40CC7B64 : { *(.s_dt) } :p_dt
  .s_clock    0x40CC8040 : { *(.s_clock) } :p_clock
  .s_get      0x41012D68 : { *(.s_get) } :p_get
  .s_set      0x4101320C : { *(.s_set) } :p_set
  .s_icopy    0x410161F0 : { *(.s_icopy) } :p_icopy
  .s_slot     0x410157E0 : { *(.s_slot) } :p_slot
  .s_nbody    0x408703B8 : { *(.s_nbody) } :p_nbody
  .s_tick     0x4040771C : { *(.s_tick) } :p_tick
  /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) }
}
