/* Daily folder harness (j0): stock routines the tested code calls, and the continuation 0x40866264 of the stock
   "create the next file" routine, are stubs at their real 3.11 addresses. */
ENTRY(_start)
PHDRS { low PT_LOAD; p_redraw PT_LOAD; p_text PT_LOAD; p_content PT_LOAD; p_child PT_LOAD; p_refresh PT_LOAD; p_new PT_LOAD; p_can PT_LOAD; p_sref PT_LOAD; p_room PT_LOAD; p_dt PT_LOAD; p_get PT_LOAD; p_set PT_LOAD; }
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
  .s_new      0x40869F64 : { *(.s_new) } :p_new
  .s_can      0x4086A048 : { *(.s_can) } :p_can
  .s_room     0x40866264 : { *(.s_room) } :p_room
  .s_dt       0x40CC7B64 : { *(.s_dt) } :p_dt
  .s_get      0x41012D68 : { *(.s_get) } :p_get
  .s_set      0x4101320C : { *(.s_set) } :p_set
  /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) }
}
