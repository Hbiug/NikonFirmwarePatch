/* Instruction-level test of the h0 Auto ISO dial code.
 *
 * run.py loads the patch's code (0x409FC000..0x40A00000) and the stock value tables it reads (maximum sensitivity
 * 0x43A19188.., minimum shutter speed 0x42B28508) from the built EG image at their real addresses, and passes the two
 * entry points read from the image: AI_ENTRY = the target of the branch at 0x40D4654C (ISO button dial routine) and
 * MS_ENTRY = the target of the branch at 0x40D2F094 (A-mode free dial, easy exposure compensation test).  GetDS
 * (0x41012C84) and set-item (0x410D61D0) are stubs over a small item table; the stock continuations are stubs that
 * record which one was reached with which registers: 0x40D46550 (rest of the ISO dial routine, after its first
 * instruction), 0x40D2F098 (stock easy EC path) and 0x40D2F938 (the dispatcher's common exit).  The free-dial entry is
 * reached in the middle of the stock dispatcher, so the trampoline checks that x19..x28 and sp come back unchanged.
 * Run against the stock image (--stock) the two sites are not branches: run.py passes the stock words' own
 * addresses, which are not loaded, and the checks must fail.
 */
typedef unsigned char u8;
typedef unsigned int u32;
typedef int s32;
typedef unsigned long u64;
#define UART (*(volatile u32 *)0x09000000UL)
static void putc_(char c) { UART = (u32)c; }
static void puts_(const char *s) { while (*s) putc_(*s++); }
static void putdec(u64 v) { char b[24]; int n = 0; do { b[n++] = '0' + v % 10; v /= 10; } while (v); while (n) putc_(b[--n]); }
static void halt(int code) {
    static u64 blk[2];
    blk[0] = 0x20026; blk[1] = (u64)code;
    register u64 x0 __asm__("x0") = 0x18;
    register u64 x1 __asm__("x1") = (u64)blk;
    __asm__ volatile("hlt #0xf000" :: "r"(x0), "r"(x1) : "memory");
    for (;;) {}
}
static int checks, failures;
static void check(int ok, const char *name) {
    checks++; if (!ok) failures++;
    puts_(ok ? "PASS " : "FAIL "); puts_(name); putc_('\n');
}

/* ---- item table ----------------------------------------------------------------------------------------------- */
enum { MOVIE, AUTO, STEP, MAX, BUSY, MODE, SWAP, MTYPE, MVAL, NITEMS };
static const u32 ids[NITEMS] = {0x218C, 0x700060A, 0x60017F4, 0x300060B, 0x4004402, 0x2123, 0x2001A46, 0x200060E, 0x2000610};
static s32 val[NITEMS];
static u32 sets, set_id[4]; static s32 set_val[4]; static u32 unknown_get;
__attribute__((noinline, used)) s32 c_get(u32 id) {
    for (int i = 0; i < NITEMS; i++) if (ids[i] == id) return val[i];
    unknown_get = id; return 0x5A5A;
}
__attribute__((noinline, used)) u32 c_set(u32 id, s32 v) {
    if (sets < 4) { set_id[sets] = id; set_val[sets] = v; }
    sets++;
    for (int i = 0; i < NITEMS; i++) if (ids[i] == id) val[i] = v;
    return 0;
}
__asm__(".section .s_get,\"ax\"\n    b c_get\n"
        ".section .s_set,\"ax\"\n    b c_set\n.text\n");

/* ---- stock continuations: record registers ------------------------------------------------------------------- */
u64 seen[16]; u32 reached;      /* 1 ISO rest, 2 easy EC path, 3 exit */
__asm__(".section .s_iso,\"ax\"\n"
        "    adrp x9, seen\n    add x9, x9, :lo12:seen\n"
        "    stp x0, x1, [x9]\n    str x2, [x9, #16]\n    mov x10, sp\n    str x10, [x9, #24]\n"
        "    adrp x9, reached\n    mov w10, #1\n    str w10, [x9, :lo12:reached]\n"
        "    add sp, sp, #0x70\n    ret\n"
        ".section .s_ec,\"ax\"\n    mov w11, #2\n    b record\n"
        ".section .s_exit,\"ax\"\n    mov w11, #3\n    b record\n"
        ".text\nrecord:\n"
        "    adrp x9, reached\n    str w11, [x9, :lo12:reached]\n"
        "    adrp x9, seen\n    add x9, x9, :lo12:seen\n"
        "    stp x19, x20, [x9, #32]\n    stp x21, x22, [x9, #48]\n    stp x23, x24, [x9, #64]\n"
        "    stp x25, x26, [x9, #80]\n    stp x27, x28, [x9, #96]\n    mov x10, sp\n    str x10, [x9, #112]\n"
        "    ret\n");

/* free-dial trampoline: x0 = entry, x1 = w28 (easy EC), x2 = w23 (sub), x3 = w25 (main) */
u64 tramp_sp;
extern void free_call(u64 entry, u64 w28, u64 w23, u64 w25);
__asm__(".text\n.global free_call\nfree_call:\n"
        "    stp x29, x30, [sp, #-0x60]!\n    stp x19, x20, [sp, #0x10]\n    stp x21, x22, [sp, #0x20]\n"
        "    stp x23, x24, [sp, #0x30]\n    stp x25, x26, [sp, #0x40]\n    stp x27, x28, [sp, #0x50]\n"
        "    mov x28, x1\n    mov x23, x2\n    mov x25, x3\n"
        "    mov x19, #0x1919\n    mov x20, #0x2020\n    mov x21, #0x2121\n    mov x22, #0x2222\n"
        "    mov x24, #0x2424\n    mov x26, #0x2626\n    mov x27, #0x2727\n"
        "    adrp x9, tramp_sp\n    mov x10, sp\n    str x10, [x9, :lo12:tramp_sp]\n"
        "    blr x0\n"
        "    ldp x19, x20, [sp, #0x10]\n    ldp x21, x22, [sp, #0x20]\n    ldp x23, x24, [sp, #0x30]\n"
        "    ldp x25, x26, [sp, #0x40]\n    ldp x27, x28, [sp, #0x50]\n    ldp x29, x30, [sp], #0x60\n    ret\n");

typedef void (*iso_fn)(s32 main, s32 sub, u32 flag);
#define ISO ((iso_fn)AI_ENTRY)

static void reset(void) {
    val[MOVIE] = 0; val[AUTO] = 1; val[STEP] = 0; val[MAX] = 312; val[BUSY] = 0; val[MODE] = 0x1F; val[SWAP] = 0;
    val[MTYPE] = 0; val[MVAL] = 120;
    sets = 0; reached = 0; unknown_get = 0;
    for (int i = 0; i < 16; i++) seen[i] = 0xDEAD;
}
static u64 iso_sp;
static int iso(s32 main, s32 sub, u32 flag) {
    sets = 0; reached = 0;
    __asm__ volatile("mov %0, sp" : "=r"(iso_sp));
    ISO(main, sub, flag);
    return reached == 1 && (u32)seen[1] == (u32)sub && (u32)seen[2] == flag && seen[3] == iso_sp - 0x70 - 0;
}
static int free_dial(u32 easy, s32 sub, s32 main) {
    sets = 0; reached = 0;
    free_call(MS_ENTRY, easy, (u32)sub, (u32)main);
    return seen[0 + 4] == 0x1919 && seen[5] == 0x2020 && seen[6] == 0x2121 && seen[7] == 0x2222 && (u32)seen[8] == (u32)sub &&
           seen[9] == 0x2424 && (u32)seen[10] == (u32)main && seen[11] == 0x2626 && seen[12] == 0x2727 &&
           (u32)seen[13] == easy && seen[14] == tramp_sp;
}

int main_(void) {
    /* ---- ISO button + main dial ---- */
    reset();
    check(iso(1, 0, 1) && (u32)seen[0] == 0 && sets == 1 && set_id[0] == 0x300060B && set_val[0] == 320,
          "Auto ISO on, 1/3 EV: +1 -> maximum 25600 -> Hi 0.3 (320), stock runs with main delta 0");
    check(iso(1, 0, 1) && val[MAX] == 328 && iso(1, 0, 1) && val[MAX] == 336 && iso(1, 0, 1) && val[MAX] == 360 &&
          iso(1, 0, 1) && val[MAX] == 360 && sets == 0, "up to Hi 2.0 (360), then clamped (no set)");
    check(iso(-1, 0, 1) && val[MAX] == 336, "-1 from Hi 2.0 -> Hi 1.0");
    val[MAX] = 128; check(iso(-1, 0, 1) && val[MAX] == 120 && iso(-1, 0, 1) && val[MAX] == 120 && sets == 0, "down to ISO 100, then clamped");
    val[MAX] = 120; check(iso(3, 0, 1) && val[MAX] == 144, "+3 in one report: 3 steps");
    val[MAX] = 125; check(iso(1, 0, 1) && val[MAX] == 136, "value between steps: next step up from the entry at or above it");
    val[MAX] = 400; check(iso(-1, 0, 1) && val[MAX] == 336, "value above the table: from the last entry");
    reset(); val[STEP] = 1; check(iso(1, 0, 1) && val[MAX] == 324, "1/2 EV step: 312 -> 324");
    reset(); val[STEP] = 2; check(iso(1, 0, 1) && val[MAX] == 336, "1 EV step: 312 -> 336");
    reset(); val[STEP] = 2; val[MAX] = 300; check(iso(-1, 0, 1) && val[MAX] == 288, "1 EV, off-table 300: from 312 one step down");
    reset(); val[AUTO] = 0; check(iso(1, 0, 1) && (u32)seen[0] == 1 && sets == 0, "Auto ISO off: stock with the main delta");
    reset(); val[MOVIE] = 1; check(iso(1, 0, 1) && (u32)seen[0] == 1 && sets == 0, "movie: stock with the main delta");
    reset(); check(iso(0, -1, 0) && (u32)seen[0] == 0 && sets == 0, "sub dial only: stock unchanged (Auto ISO toggle)");
    reset(); check(iso(1, -1, 1) && (u32)seen[0] == 0 && val[MAX] == 320, "main and sub together: main used, sub passed on");
    check(unknown_get == 0, "no other item read");
    /* ---- free dial in A ---- */
    reset();
    check(free_dial(2, 0, 1) && reached == 2 && sets == 0, "easy EC on: stock easy EC path, registers intact");
    reset();
    check(free_dial(0, 5, 1) && reached == 3 && sets == 2 && set_id[0] == 0x200060E && set_val[0] == 1 &&
          set_id[1] == 0x2000610 && set_val[1] == 128, "easy EC off, A, Auto ISO: main +1 -> manual, 1/30 (120) -> 128; exit, registers intact");
    check(free_dial(0, 0, 2) && sets == 1 && val[MVAL] == 144, "already manual: only the value (+2 -> 144)");
    check(free_dial(0, 0, -1) && val[MVAL] == 136, "-1: one step slower");
    val[MVAL] = 336; check(free_dial(0, 0, 1) && sets == 0 && val[MVAL] == 336, "fastest (336): clamped");
    val[MVAL] = -112; check(free_dial(0, 0, -1) && val[MVAL] == -120 && free_dial(0, 0, -1) && sets == 0, "down to 30 s (-120), then clamped");
    val[MVAL] = 292; check(free_dial(0, 0, 1) && val[MVAL] == 296, "value between steps: next step faster");
    val[MVAL] = 320; check(free_dial(0, 0, -1) && val[MVAL] == 312 && free_dial(0, 0, 1) && val[MVAL] == 320, "1/3 steps around 320");
    reset(); val[SWAP] = 1;
    check(free_dial(0, 1, 7) && val[MVAL] == 128 && val[MTYPE] == 1, "swapped dials: the sub dial (w23) is used");
    reset(); val[SWAP] = 1; check(free_dial(0, 0, 1) && reached == 3 && sets == 0, "swapped, sub 0: nothing");
    reset(); check(free_dial(0, 3, 0) && sets == 0 && reached == 3, "not swapped, main 0: nothing");
    reset(); val[MODE] = 0x1E; check(free_dial(0, 0, 1) && sets == 0 && reached == 3, "S mode: nothing");
    reset(); val[MODE] = 0x1D; check(free_dial(0, 0, 1) && sets == 0, "P mode: nothing");
    reset(); val[AUTO] = 0; check(free_dial(0, 0, 1) && sets == 0, "Auto ISO off: nothing");
    reset(); val[MOVIE] = 1; check(free_dial(0, 0, 1) && sets == 0, "movie: nothing");
    reset(); val[BUSY] = 1; check(free_dial(0, 0, 1) && sets == 0, "input busy item set: nothing");
    check(unknown_get == 0, "no other item read");
    puts_(failures ? "SOME CHECKS FAILED\n" : "ALL CHECKS PASSED\n");
    halt(failures ? 1 : 0);
    return 0;
}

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
