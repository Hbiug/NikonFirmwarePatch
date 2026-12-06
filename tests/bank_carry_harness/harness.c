/* Instruction-level test of the bank carry (h9 / i2): the custom frame's padding bytes after item 0x1AC6 follow the
 * bank copies.  run.py loads the patch's code block from the built EG image at its real address and passes
 * BC_COPY = the target of the call at 0x410135C0 (the bank copy loop's item copy).  The stock item copy 0x410161F0
 * and slot lookup 0x410157E0 are stubs at their real addresses (link.ld); slot memory is harness arrays
 * (slot 0 live, 1..4 banks A..D). */
typedef unsigned char u8;
typedef unsigned int u32;
typedef unsigned long u64;
#define UART (*(volatile u32 *)0x09000000UL)
static void putc_(char c) { UART = (u32)c; }
static void puts_(const char *s) { while (*s) putc_(*s++); }
static void halt(int code) {
    static u64 blk[2];
    blk[0] = 0x20026; blk[1] = (u64)code;
    register u64 x0 __asm__("x0") = 0x18;
    register u64 x1 __asm__("x1") = (u64)blk;
    __asm__ volatile("hlt #0xf000" :: "r"(x0), "r"(x1) : "memory");
    for (;;) {}
}
static int checks, failures;
static void check(int ok, const char *name) { checks++; if (!ok) failures++; puts_(ok ? "PASS " : "FAIL "); puts_(name); putc_('\n'); }

static u8 m1ac6[5][4], m120b[5][4], moth[5][4], mname[5][4], mnum[5][4];
#define SWITCH (*(volatile u8 *)0xA03D5C029UL)   /* daily folder switch, bit 0 (j0) */
static u32 icopy_calls, icopy_src, icopy_dst, icopy_id, icopy_ret = 1, slot_fail = 99, slot_calls; static u32 *icopy_chg;
static u8 *slot_of(u32 slot, u32 id) {
    u32 k = id & 0xFFFFFF;
    return k == 0x1AC6 ? m1ac6[slot] : k == 0x120B ? m120b[slot] : k == 0x600 ? mname[slot] : k == 0x601 ? mnum[slot] : moth[slot];
}
__attribute__((noinline, used)) u32 c_icopy(u32 src, u32 dst, u32 id, u32 *chg) {
    icopy_calls++; icopy_src = src; icopy_dst = dst; icopy_id = id; icopy_chg = chg;
    if (icopy_ret & 1) slot_of(dst, id)[0] = slot_of(src, id)[0];
    if (chg) *chg = 0x55;
    return icopy_ret;
}
__attribute__((noinline, used)) u32 c_slot(u32 slot, u32 id, u8 **out) {
    slot_calls++;
    if (slot == slot_fail || slot > 4) return 0;  /* slot 5 (extended stash) not modelled */
    *out = slot_of(slot, id);
    return 1;
}
__asm__(".section .s_icopy,\"ax\"\n    b c_icopy\n"
        ".section .s_slot,\"ax\"\n    b c_slot\n"
        ".text\n");
typedef u32 (*copy_fn)(u32, u32, u32, u32 *);
/* reg_test(fn, out): x19..x28 = 19..28, fn(1, 0, 0x1AC6, NULL), then x19..x28 -> out[0..9] */
extern void reg_test(u64 fn, u64 *out);
__asm__(".text\n.global reg_test\nreg_test:\n"
        "    stp x29, x30, [sp, #-96]!\n    stp x19, x20, [sp, #16]\n    stp x21, x22, [sp, #32]\n    stp x23, x24, [sp, #48]\n"
        "    stp x25, x26, [sp, #64]\n    stp x27, x28, [sp, #80]\n    mov x9, x0\n    mov x29, x1\n"
        "    mov x19, #19\n    mov x20, #20\n    mov x21, #21\n    mov x22, #22\n    mov x23, #23\n    mov x24, #24\n"
        "    mov x25, #25\n    mov x26, #26\n    mov x27, #27\n    mov x28, #28\n"
        "    mov w0, #1\n    mov w1, #0\n    mov w2, #0x1ac6\n    mov x3, xzr\n    blr x9\n"
        "    stp x19, x20, [x29]\n    stp x21, x22, [x29, #16]\n    stp x23, x24, [x29, #32]\n    stp x25, x26, [x29, #48]\n"
        "    stp x27, x28, [x29, #64]\n"
        "    ldp x19, x20, [sp, #16]\n    ldp x21, x22, [sp, #32]\n    ldp x23, x24, [sp, #48]\n    ldp x25, x26, [sp, #64]\n"
        "    ldp x27, x28, [sp, #80]\n    ldp x29, x30, [sp], #96\n    ret\n");
static void fill(u8 m[5][4], u8 base) { for (int s = 0; s < 5; s++) for (int i = 0; i < 4; i++) m[s][i] = (u8)(base + 16 * s + i); }

int main_(void) {
    copy_fn COPY = (copy_fn)BC_COPY;
    u32 chg = 0, r;
    fill(m1ac6, 0x80); fill(m120b, 0x10); fill(moth, 0x40);
    r = COPY(3, 0, 0x4001AC6, &chg);
    check(r == 1 && icopy_calls == 1 && icopy_src == 3 && icopy_dst == 0 && icopy_id == 0x4001AC6 && icopy_chg == &chg && chg == 0x55,
          "the stock item copy runs first with the caller's arguments, its result returned");
    check(m1ac6[0][0] == 0x80 + 48 && m1ac6[0][1] == 0x80 + 49 && m1ac6[0][2] == 0x80 + 50 && m1ac6[0][3] == 0x80 + 51 && m1ac6[3][1] == 0x80 + 49,
          "0x1AC6 (custom frame) bank C -> live: value + padding bytes 1..3");
    r = COPY(0, 2, 0x700120B, &chg);
    check(r == 1 && m120b[2][0] == 0x10 && m120b[2][1] == 0x10 + 32 + 1, "0x120B (former date-folder switch): stock copy only (i2)");
    r = COPY(1, 0, 0x7001209, &chg);
    check(r == 1 && moth[0][0] == 0x40 + 16 && moth[0][1] == 0x41 && moth[0][2] == 0x42 && moth[0][3] == 0x43, "another item: stock copy only");
    check(slot_calls == 2, "slot lookups only for the carrier");
    fill(m1ac6, 0x80); icopy_ret = 0;
    r = COPY(0, 1, 0x4001AC6, &chg);
    check(r == 0 && m1ac6[1][1] == 0x80 + 16 + 1, "stock copy failed: nothing carried, result 0");
    icopy_ret = 1; slot_fail = 4;
    r = COPY(0, 4, 0x4001AC6, &chg);
    check(r == 1 && m1ac6[4][1] == 0x80 + 64 + 1, "destination slot lookup fails: nothing carried");
    slot_fail = 0;
    r = COPY(0, 2, 0x4001AC6, &chg);
    check(r == 1 && m1ac6[2][1] == 0x80 + 32 + 1, "source slot lookup fails: nothing carried");
    slot_fail = 99; icopy_ret = 3; fill(m1ac6, 0x80);
    r = COPY(0, 1, 0x4001AC6, &chg);
    check(r == 3 && m1ac6[1][1] == 0x81, "stock result with other bits: carried, result passed unchanged");
    icopy_ret = 1;
    /* a Custom Settings bank switch end to end: store live -> A, load B -> live, and back */
    for (int s_ = 0; s_ < 5; s_++) for (int i = 0; i < 4; i++) m1ac6[s_][i] = 0;
    m1ac6[0][1] = 4; m1ac6[0][2] = 5; m1ac6[0][3] = 3; for (int i = 0; i < 4; i++) m1ac6[1][i] = 0xEE;
    COPY(0, 1, 0x4001AC6, &chg); COPY(2, 0, 0x4001AC6, &chg);
    check(m1ac6[1][1] == 4 && m1ac6[1][2] == 5 && m1ac6[1][3] == 3 && m1ac6[0][1] == 0 && m1ac6[0][3] == 0,
          "A -> B: A keeps frame 4/5/3, live now B's (default)");
    COPY(0, 2, 0x4001AC6, &chg); COPY(1, 0, 0x4001AC6, &chg);
    check(m1ac6[0][1] == 4 && m1ac6[0][2] == 5 && m1ac6[0][3] == 3, "B -> A: A's frame back in live");
    /* j0: daily folder on -> bank-to-live copies of the folder name 0x2000600 / number 0x601 are skipped */
    fill(mname, 0x20); fill(mnum, 0x60); SWITCH = 0; icopy_calls = 0;
    r = COPY(2, 0, 0x2000600, &chg);
    check(r == 1 && icopy_calls == 1 && mname[0][0] == 0x20 + 32, "switch off: folder name bank B -> live copied (stock)");
    r = COPY(2, 0, 0x601, &chg);
    check(r == 1 && icopy_calls == 2 && mnum[0][0] == 0x60 + 32, "switch off: folder number bank B -> live copied (stock)");
    fill(mname, 0x20); fill(mnum, 0x60); SWITCH = 1; icopy_calls = 0; chg = 0x99; slot_calls = 0;
    r = COPY(3, 0, 0x2000600, &chg);
    check(r == 1 && icopy_calls == 0 && chg == 0 && mname[0][0] == 0x20 && slot_calls == 0, "switch on: folder name C -> live skipped (copied, unchanged)");
    chg = 0x99;
    r = COPY(4, 0, 0x601, &chg);
    check(r == 1 && icopy_calls == 0 && chg == 0 && mnum[0][0] == 0x60, "switch on: folder number D -> live skipped");
    chg = 0x99;
    r = COPY(5, 0, 0x601, &chg);
    check(r == 1 && icopy_calls == 0 && chg == 0, "switch on: extended stash -> live skipped");
    r = COPY(0, 1, 0x2000600, &chg);
    check(r == 1 && icopy_calls == 1 && mname[1][0] == 0x20, "switch on: live -> bank A still stored (name)");
    r = COPY(0, 2, 0x601, &chg);
    check(r == 1 && icopy_calls == 2 && mnum[2][0] == 0x60, "switch on: live -> bank B still stored (number)");
    r = COPY(1, 0, 0x2000602, &chg);
    check(r == 1 && icopy_calls == 3, "switch on: another storage item (0x2000602) copied (stock)");
    fill(m1ac6, 0x80);
    r = COPY(3, 0, 0x4001AC6, &chg);
    check(r == 1 && icopy_calls == 4 && m1ac6[0][1] == 0x80 + 49, "switch on: custom frame carry unaffected");
    SWITCH = 2;
    mname[1][0] = 0x31;
    r = COPY(1, 0, 0x2000600, &chg);
    check(r == 1 && icopy_calls == 5 && mname[0][0] == 0x31, "switch byte 2 (bit 0 clear): off");
    SWITCH = 3; chg = 0x99;
    r = COPY(1, 0, 0x601, &chg);
    check(r == 1 && icopy_calls == 5 && chg == 0, "switch byte 3 (bit 0 set): on");
    SWITCH = 0;
    /* callee-saved registers */
    {
        static u64 out[10];
        reg_test((u64)COPY, out);
        int ok = 1;
        for (int i = 0; i < 10; i++) if (out[i] != (u64)(19 + i)) ok = 0;
        check(ok, "x19..x28 preserved");
    }
    puts_(failures ? "SOME CHECKS FAILED\n" : "ALL CHECKS PASSED\n");
    halt(failures ? 1 : 0);
    return 0;
}

static void putdec(u64 v) { char b[24]; int n = 0; do { b[n++] = '0' + v % 10; v /= 10; } while (v); while (n) putc_(b[--n]); }
__attribute__((noinline, used)) void fault(u64 elr, u64 far) {
    puts_("FAIL exception at "); putdec(elr); puts_(" far "); putdec(far); putc_('\n');
    halt(2);
}
__asm__(".section .text.start,\"ax\"\n"
        ".global _start\n_start:\n"
        "    ldr x0, =0x40F00000\n    mov sp, x0\n"
        "    mov x0, #(3 << 20)\n    msr cpacr_el1, x0\n    isb\n"
        "    adr x0, vectors\n    msr vbar_el1, x0\n"
        "    bl main_\n1:  b 1b\n"
        ".text\n.balign 2048\nvectors:\n"
        ".rept 16\n    ldr x1, =0x40F00000\n    mov sp, x1\n    mrs x0, elr_el1\n    mrs x1, far_el1\n    bl fault\n.balign 128\n.endr\n"
        ".text\n");
