/* Instruction-level test of the Auto ISO code (h5: ISO held with Auto ISO on: main dial = Auto ISO maximum, sub dial
 * (P / A) = minimum shutter speed, both shown in the live-view ISO / shutter fields).
 *
 * run.py loads the patch's code and maps (0x409FC000..0x40A00000), the stock read-only data the code and the checks use
 * (0x42AF0000..0x42B30000 and 0x439F7000..: shutter display strings 0x42AFA1A8, minimum shutter table 0x42B28508; 0x43A19000..: the
 * maximum sensitivity tables) from the built EG image at their real addresses, and passes the entry points read from
 * the image: DIAL_ENTRY (branch at 0x40D4654C, ISO dial routine), STATE_ENTRY (0x40424D28, shooting-state builder:
 * shutter display index), COLOR_ENTRY (0x4041F46C, shutter drawer colour), ISO_ENTRY (0x40424D54, builder: ISO keys).
 * Stubs at the real addresses: GetDS 0x41012C84 and set-item 0x410D61D0 over a small item table, and the stock
 * continuations 0x40D46550 / 0x40424D2C / 0x4041F470 / 0x40424D58, which record the registers they were reached with.
 * The RAM words the code reads (held function 0xA0321EE08, GUI state 0xA0281E02C, recall flag 0xA0321EF84) are plain
 * guest RAM.  With --stock the entries are the stock instructions' own addresses, which are not loaded: checks fail.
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
static int streq(const char *a, const char *b) { while (*a && *a == *b) { a++; b++; } return *a == *b; }
#define RAM32(a) (*(volatile u32 *)(a))
#define RAM8(a) (*(volatile u8 *)(a))
#define HELD RAM32(0xA0321EE08UL)
#define GUI_STATE RAM32(0xA0281E02CUL)
#define RECALL_FLAG RAM8(0xA0321EF84UL)
#define MS_TABLE ((const s32 *)0x42B28508UL)          /* {code, menu id} x 60, fastest first */
#define DISP_STR ((const char *const *)0x42AFA1A8UL)  /* shutter display strings, 85 */
static const u32 *const max_tables[3] = {(const u32 *)0x43A19770UL, (const u32 *)0x43A196D0UL, (const u32 *)0x43A19858UL};
static const u32 max_counts[3] = {29, 20, 11};

/* ---- item table ----------------------------------------------------------------------------------------------- */
enum { MOVIE, AUTO, MAX, MODE, MTYPE, MVAL, RECALL, STEP, NITEMS };
static const u32 ids[NITEMS] = {0x218C, 0x700060A, 0x300060B, 0x2123, 0x200060E, 0x2000610, 0x60017D7, 0x60017F4};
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

/* ---- stock continuations ------------------------------------------------------------------------------------- */
u64 seen[34]; u32 reached;     /* 1 dial rest, 2 state, 3 colour, 4 ISO keys; seen = x0..x30, sp */
u64 dial_seen[4];
__asm__(".section .s_dial,\"ax\"\n"
        "    adrp x9, dial_seen\n    add x9, x9, :lo12:dial_seen\n"
        "    stp x0, x1, [x9]\n    str x2, [x9, #16]\n    mov x10, sp\n    str x10, [x9, #24]\n"
        "    adrp x9, reached\n    mov w10, #1\n    str w10, [x9, :lo12:reached]\n"
        "    add sp, sp, #0x70\n    ret\n"
        ".section .s_state,\"ax\"\n    str x9, [sp, #-16]!\n    mov w9, #2\n    b record\n"
        ".section .s_color,\"ax\"\n    str x9, [sp, #-16]!\n    mov w9, #3\n    b record\n"
        ".section .s_iso,\"ax\"\n    str x9, [sp, #-16]!\n    mov w9, #4\n    b record\n"
        ".text\nrecord:\n"                  /* x9 saved on the stack; x18 is free (the entry register) */
        "    adrp x18, reached\n    str w9, [x18, :lo12:reached]\n"
        "    ldr x9, [sp], #16\n"
        "    adrp x18, seen\n    add x18, x18, :lo12:seen\n"
        "    stp x0, x1, [x18, #0]\n    stp x2, x3, [x18, #16]\n    stp x4, x5, [x18, #32]\n    stp x6, x7, [x18, #48]\n"
        "    stp x8, x9, [x18, #64]\n    stp x10, x11, [x18, #80]\n    stp x12, x13, [x18, #96]\n    stp x14, x15, [x18, #112]\n"
        "    stp x16, x17, [x18, #128]\n    str xzr, [x18, #144]\n    stp x19, x20, [x18, #152]\n    stp x21, x22, [x18, #168]\n"
        "    stp x23, x24, [x18, #184]\n    stp x25, x26, [x18, #200]\n    stp x27, x28, [x18, #216]\n    stp x29, x30, [x18, #232]\n"
        "    mov x10, sp\n    str x10, [x18, #248]\n"
        "    ret\n");

/* site trampoline: x0 = entry, x1 = x19, x2 = x20, x3 = x22; every other register gets a known value */
u64 site_sp;
extern void site_call(u64 entry, u64 x19, u64 x20, u64 x22);
__asm__(".text\n.global site_call\nsite_call:\n"
        "    stp x29, x30, [sp, #-0x60]!\n    stp x19, x20, [sp, #0x10]\n    stp x21, x22, [sp, #0x20]\n"
        "    stp x23, x24, [sp, #0x30]\n    stp x25, x26, [sp, #0x40]\n    stp x27, x28, [sp, #0x50]\n"
        "    mov x18, x0\n    mov x19, x1\n    mov x20, x2\n    mov x22, x3\n"
        "    mov x0, #0x100\n    mov x1, #0x101\n    mov x2, #0x102\n    mov x3, #0x103\n    mov x4, #0x104\n"
        "    mov x5, #0x105\n    mov x6, #0x106\n    mov x7, #0x107\n    mov x8, #0x108\n    mov x9, #0x109\n"
        "    mov x10, #0x10a\n    mov x11, #0x10b\n    mov x12, #0x10c\n    mov x13, #0x10d\n    mov x14, #0x10e\n"
        "    mov x15, #0x10f\n    mov x16, #0x110\n    mov x17, #0x111\n    mov x21, #0x215\n    mov x23, #0x217\n"
        "    mov x24, #0x218\n    mov x25, #0x219\n    mov x26, #0x21a\n    mov x27, #0x21b\n    mov x28, #0x21c\n"
        "    mov x29, #0x21d\n"
        "    adrp x9, site_sp\n    mov x10, sp\n    str x10, [x9, :lo12:site_sp]\n    mov x9, #0x109\n    mov x10, #0x10a\n"
        "    blr x18\n"
        "    ldp x27, x28, [sp, #0x50]\n    ldp x25, x26, [sp, #0x40]\n    ldp x23, x24, [sp, #0x30]\n"
        "    ldp x21, x22, [sp, #0x20]\n    ldp x19, x20, [sp, #0x10]\n    ldp x29, x30, [sp], #0x60\n    ret\n");
/* registers at the continuation: x0..x17 except x8 (the replayed load's destination), x21, x23..x29, sp as given */
static int regs_ok(u64 x19, u64 x20, u64 x22) {
    for (int i = 0; i < 18; i++) if (i != 8 && seen[i] != 0x100u + i) return 0;
    return seen[19] == x19 && seen[20] == x20 && seen[21] == 0x215 && seen[22] == x22 && seen[23] == 0x217 &&
           seen[24] == 0x218 && seen[25] == 0x219 && seen[26] == 0x21a && seen[27] == 0x21b && seen[28] == 0x21c &&
           seen[29] == 0x21d && seen[31] == site_sp;
}

/* ---- dial routine ------------------------------------------------------------------------------------------- */
typedef void (*dial_fn)(s32 main, s32 sub, u32 flag);
static u64 dial_sp;
static int dial(s32 main, s32 sub, u32 flag, s32 want_main, s32 want_sub) {
    sets = 0; reached = 0;
    __asm__ volatile("mov %0, sp" : "=r"(dial_sp));
    ((dial_fn)DIAL_ENTRY)(main, sub, flag);
    return reached == 1 && (s32)dial_seen[0] == want_main && (s32)dial_seen[1] == want_sub && dial_seen[2] == flag &&
           dial_seen[3] == dial_sp - 0x70;
}
static s32 tval(int t, int i) { return (s32)max_tables[t][2 * i]; }
static int tindex(int t, s32 v) { for (u32 i = 0; i < max_counts[t]; i++) if (tval(t, i) >= v) return (int)i; return (int)max_counts[t] - 1; }

/* ---- display hooks ------------------------------------------------------------------------------------------- */
static u8 block[0x200] __attribute__((aligned(16)));
static int state(u32 before, u32 *after) {       /* builder shutter index: block + 0xC, replayed ldr w8 */
    *(volatile u32 *)(block + 0xC) = before; reached = 0;
    site_call(STATE_ENTRY, 0x213, 0x214, (u64)block);
    *after = *(volatile u32 *)(block + 0xC);
    return reached == 2 && (u32)seen[8] == *after && regs_ok(0x213, 0x214, (u64)block);
}
static int isokeys(u8 a41, u8 a1ac, u8 *b41, u8 *b1ac) {
    block[0x41] = a41; block[0x1AC] = a1ac; reached = 0;
    site_call(ISO_ENTRY, 0x213, 0x214, (u64)block);
    *b41 = block[0x41]; *b1ac = block[0x1AC];
    return reached == 4 && (u32)seen[8] == *b41 && regs_ok(0x213, 0x214, (u64)block);
}
static int colour(u32 *x19) {                   /* drawer: x20 = state block, replayed ldr w20, [x20, #0xc] */
    *(volatile u32 *)(block + 0xC) = 0x33; reached = 0;
    site_call(COLOR_ENTRY, 0x38, (u64)block, 0x216);
    *x19 = (u32)seen[19];
    return reached == 3 && seen[20] == 0x33 && seen[8] == 0x108 && seen[22] == 0x216 && seen[31] == site_sp;
}
static const char *shown(u32 idx) { return idx < 85 ? DISP_STR[idx] : "?"; }

static void reset(void) {
    val[MOVIE] = 0; val[AUTO] = 1; val[MAX] = 312; val[MODE] = 0x1F; val[MTYPE] = 0; val[MVAL] = 120; val[RECALL] = 0;
    val[STEP] = 0; sets = 0; reached = 0; unknown_get = 0;
    HELD = 0; GUI_STATE = 0; RECALL_FLAG = 0;
}

int main_(void) {
    /* ---- ISO + main dial: Auto ISO maximum ---- */
    reset();
    int i = tindex(0, 312);
    check(dial(1, 0, 1, 0, 0) && sets == 1 && set_id[0] == 0x300060B && set_val[0] == tval(0, i + 1),
          "main +1 (1/3 EV): maximum one table step up, main delta removed from the stock call");
    check(dial(-1, 0, 1, 0, 0) && sets == 1 && set_val[0] == 312, "main -1: back to 25600");
    check(dial(2, 0, 1, 0, 0) && sets == 1 && set_val[0] == tval(0, i + 2), "main +2: two steps");
    reset(); val[MAX] = 360; check(dial(1, 0, 1, 0, 0) && sets == 0, "at Hi 2.0: clamped, no write, delta still used");
    reset(); val[MAX] = 120; check(dial(-1, 0, 1, 0, 0) && sets == 0, "at ISO 100: clamped");
    reset(); val[MAX] = 316; i = tindex(0, 316);
    check(dial(1, 0, 1, 0, 0) && set_val[0] == tval(0, i + 1), "maximum between entries: steps from the next entry up");
    reset(); val[STEP] = 1; i = tindex(1, 312);
    check(dial(1, 0, 1, 0, 0) && set_val[0] == tval(1, i + 1), "ISO step 1/2 EV: the 1/2 EV table");
    reset(); val[STEP] = 2; i = tindex(2, 312);
    check(dial(-1, 0, 1, 0, 0) && set_val[0] == tval(2, i - 1), "ISO step 1 EV: the 1 EV table");
    reset(); val[AUTO] = 0; check(dial(1, 0, 1, 1, 0) && sets == 0, "Auto ISO off: stock gets the main delta");
    reset(); val[MOVIE] = 1; check(dial(1, 0, 1, 1, 0) && sets == 0, "movie: stock");
    reset(); val[RECALL] = 0x10; GUI_STATE = 0x27; check(dial(1, 0, 1, 1, 0) && sets == 0, "recall editing (GUI state 0x27): stock");
    reset(); val[RECALL] = 0x10; RECALL_FLAG = 1; check(dial(1, 0, 1, 1, 0) && sets == 0, "recall editing (flag): stock");
    reset(); val[RECALL] = 0x10; check(dial(1, 0, 1, 0, 0) && sets == 1, "recall bit without its context: maximum");
    /* ---- ISO + sub dial: minimum shutter speed ---- */
    reset(); val[MVAL] = 288;
    check(dial(0, -1, 1, 0, 0) && sets == 2 && set_id[0] == 0x200060E && set_val[0] == 1 && set_id[1] == 0x2000610 &&
          set_val[1] == 280, "sub (A, minimum Auto): type manual, 1/4000 -> 1/3200, sub delta removed");
    check(dial(0, -1, 1, 0, 0) && sets == 1 && set_val[0] == 272, "sub again: 1/2500, type already manual");
    check(dial(0, 1, 1, 0, 0) && sets == 1 && set_val[0] == 280, "sub the other way: 1/3200");
    reset(); val[MODE] = 0x1D; val[MTYPE] = 1; val[MVAL] = 336; check(dial(0, 1, 1, 0, 0) && sets == 0, "P, at 1/16000: clamped");
    reset(); val[MODE] = 0x1E; check(dial(0, -1, 1, 0, -1) && sets == 0, "S: stock (Auto ISO toggle)");
    reset(); val[MODE] = 0x20; check(dial(0, -1, 1, 0, -1) && sets == 0, "M: stock");
    reset(); val[AUTO] = 0; check(dial(0, 1, 1, 0, 1) && sets == 0, "Auto ISO off: stock (switches it on)");
    reset(); val[MTYPE] = 1; val[MVAL] = 288;
    check(dial(1, -1, 1, 0, 0) && sets == 2 && set_id[0] == 0x300060B && set_id[1] == 0x2000610, "both dials in one call: both used");
    reset(); check(dial(0, 0, 1, 0, 0) && sets == 0, "no delta: stock only");
    /* ---- ISO field: maximum while ISO is held ---- */
    u8 a, b;
    reset(); HELD = 5; val[MAX] = 320;
    check(isokeys(12, 12, &a, &b) && a == 105 && b == 105, "ISO held, maximum Hi 0.3: both ISO keys = 105 (Hi0.3)");
    val[MAX] = 120; check(isokeys(12, 12, &a, &b) && a == 6 && b == 6, "maximum ISO 100: key 6");
    val[MAX] = 312; check(isokeys(12, 12, &a, &b) && a == 54, "maximum 25600: key 54");
    val[MAX] = 328; check(isokeys(12, 12, &a, &b) && a == 107, "maximum Hi 0.7: key 107");
    val[MAX] = 360; check(isokeys(12, 12, &a, &b) && a == 112, "maximum Hi 2.0: key 112");
    val[MAX] = 200; check(isokeys(12, 12, &a, &b) && a == 26, "maximum ISO 1000: key 26");
    val[MAX] = 90; check(isokeys(12, 12, &a, &b) && a == 6, "maximum below ISO 100: clamped");
    val[MAX] = 500; check(isokeys(12, 12, &a, &b) && a == 112, "maximum above Hi 2.0: clamped");
    reset(); val[MAX] = 320; check(isokeys(12, 30, &a, &b) && a == 12 && b == 30, "not held: keys unchanged");
    HELD = 6; check(isokeys(12, 30, &a, &b) && a == 12 && b == 30, "another held function: unchanged");
    HELD = 5; val[AUTO] = 0; check(isokeys(12, 30, &a, &b) && a == 12 && b == 30, "Auto ISO off: unchanged");
    val[AUTO] = 1; val[MOVIE] = 1; check(isokeys(12, 30, &a, &b) && a == 12 && b == 30, "movie: unchanged");
    /* ---- shutter field: minimum shutter speed while ISO is held (P / A, manual minimum) ---- */
    u32 after, x19;
    reset(); HELD = 5; val[MTYPE] = 1; val[MVAL] = 280;
    check(state(40, &after) && streq(shown(after), "3200"), "held, A, minimum 1/3200: field shows 3200");
    val[MVAL] = 336; check(state(40, &after) && streq(shown(after), "16000"), "minimum 1/16000");
    val[MVAL] = 120; check(state(40, &after) && streq(shown(after), "30") && after > 28, "minimum 1/30 (fraction)");
    val[MVAL] = -120; check(state(40, &after) && streq(shown(after), "30\"") && after <= 28, "minimum 30 s");
    val[MVAL] = 283; check(state(40, &after) && streq(shown(after), "3200"), "minimum between entries: next slower entry");
    val[MODE] = 0x1D; val[MVAL] = 272; check(state(40, &after) && streq(shown(after), "2500"), "P: shown");
    val[MODE] = 0x1E; check(state(40, &after) && after == 40, "S: unchanged");
    val[MODE] = 0x20; check(state(40, &after) && after == 40, "M: unchanged");
    val[MODE] = 0x1F; val[MTYPE] = 0; check(state(40, &after) && after == 40, "minimum Auto: unchanged");
    val[MTYPE] = 1; HELD = 0; check(state(40, &after) && after == 40, "not held: unchanged");
    HELD = 5; val[AUTO] = 0; check(state(40, &after) && after == 40, "Auto ISO off: unchanged");
    /* ---- shutter colour ---- */
    reset(); HELD = 5; val[MTYPE] = 1; val[MVAL] = 280;
    check(colour(&x19) && x19 == 0x3C, "held: shutter text colour 0x3C (yellow)");
    HELD = 0; check(colour(&x19) && x19 == 0x38, "not held: stock colour kept");
    HELD = 5; val[MODE] = 0x20; check(colour(&x19) && x19 == 0x38, "M: stock colour");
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
