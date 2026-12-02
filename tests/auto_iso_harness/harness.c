/* Instruction-level test of the h1 Auto ISO code (ISO hold edits the Auto ISO maximum; A-mode free dial sets the
 * minimum shutter speed).
 *
 * run.py loads the patch's code (0x409FC000..0x40A00000) and the stock minimum-shutter table (0x42B28508) from the
 * built EG image at their real addresses, and passes the entry points read from the image: DIAL_ENTRY = target of the
 * branch at 0x40D4654C (ISO dial routine, h2), PRESS_ENTRY / RELEASE_ENTRY
 * = targets of the branches at 0x40D4CD14 / 0x40D4CDE0 (input task hold tracker: str w26 / wzr, [x29]) and MS_ENTRY =
 * target of the branch at 0x40D2F094 (A-mode free dial, easy exposure compensation test).  Stubs at the real
 * addresses: GetDS 0x41012C84 and set-item 0x410D61D0 over a small item table, the ISO table builder 0x40D4E26C
 * (a fake 1/3 EV table with typed Hi entries and one disabled entry), the multi-item set 0x40D52770, and the stock
 * continuations 0x40D4CD18 / 0x40D4CDE4 / 0x40D2F098 / 0x40D2F938, which record the registers they were reached with.
 * The RAM words the code reads or writes (swap state 0xA10002F10, ISO index 0xA0321EFC4, GUI state 0xA0281E02C,
 * recall flag 0xA0321EF84) are plain guest RAM here.  With --stock the entries are the stock instructions' own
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
#define RAM32(a) (*(volatile u32 *)(a))
#define RAM8(a) (*(volatile u8 *)(a))
#define SWAP_FLAG RAM32(0xA10002F10UL)
#define SWAP_ISO RAM32(0xA10002F14UL)
#define ISO_INDEX RAM32(0xA0321EFC4UL)
#define GUI_STATE RAM32(0xA0281E02CUL)
#define RECALL_FLAG RAM8(0xA0321EF84UL)

/* ---- item table ----------------------------------------------------------------------------------------------- */
enum { MOVIE, AUTO, MAX, BUSY, MODE, SWAP, MTYPE, MVAL, ISO, ISOTYPE, RECALL, NITEMS };
static const u32 ids[NITEMS] = {0x218C, 0x700060A, 0x300060B, 0x4004402, 0x2123, 0x2001A46, 0x200060E, 0x2000610,
                                0x7000201, 0x7000200, 0x60017D7};
static s32 val[NITEMS];
static u32 sets, set_id[4]; static s32 set_val[4]; static u32 unknown_get, multi, multi_n, multi_id[4]; static s32 multi_val[4];
__attribute__((noinline, used)) s32 c_get(u32 id) {
    for (int i = 0; i < NITEMS; i++) if (ids[i] == id) return val[i];
    unknown_get = id; return 0x5A5A;
}
static void apply(u32 id, s32 v) { for (int i = 0; i < NITEMS; i++) if (ids[i] == id) val[i] = v; }
__attribute__((noinline, used)) u32 c_set(u32 id, s32 v) {
    if (sets < 4) { set_id[sets] = id; set_val[sets] = v; }
    sets++; apply(id, v);
    return 0;
}
__attribute__((noinline, used)) u32 c_sets(const u32 *id, const s32 *v, u32 n) {
    multi++; multi_n = n;
    for (u32 i = 0; i < n && i < 4; i++) { multi_id[i] = id[i]; multi_val[i] = v[i]; apply(id[i], v[i]); }
    return 0;
}
/* fake ISO table: 16-byte entries {type, value, pad, enabled} */
struct ent { u32 type; s32 value; u32 pad; u8 en, p1, p2, p3; };
static struct ent table[40]; static u32 table_n;
#define NOTYPE 0x7FFFFFFFu
__attribute__((noinline, used)) struct ent *c_table(u32 *count) { *count = table_n; return table; }
static void make_table(void) {
    table_n = 0;
    for (s32 v = 104; v <= 336; v += 8) {
        struct ent *e = &table[table_n++];
        e->type = v >= 320 ? 2 : NOTYPE; e->value = v; e->pad = 0; e->en = 1;
    }
    table[table_n].type = 2; table[table_n].value = 360; table[table_n].en = 1; table_n++;
    table[4].en = 0;                     /* 136 disabled */
}
static s32 table_index_of(s32 v) { for (u32 i = 0; i < table_n; i++) if (table[i].value == v) return (s32)i; return -1; }
__asm__(".section .s_get,\"ax\"\n    b c_get\n"
        ".section .s_set,\"ax\"\n    b c_set\n"
        ".section .s_sets,\"ax\"\n    b c_sets\n"
        ".section .s_tab,\"ax\"\n    b c_table\n.text\n");

/* ---- stock continuations: record registers ------------------------------------------------------------------- */
u64 seen[40]; u32 reached;      /* 1 ISO dial routine rest, 2 easy EC path, 3 dispatcher exit, 4 press, 5 release */
u64 dial_seen[4];
__asm__(".section .s_dial,\"ax\"\n"
        "    adrp x9, dial_seen\n    add x9, x9, :lo12:dial_seen\n"
        "    stp x0, x1, [x9]\n    str x2, [x9, #16]\n    mov x10, sp\n    str x10, [x9, #24]\n"
        "    adrp x9, reached\n    mov w10, #1\n    str w10, [x9, :lo12:reached]\n"
        "    add sp, sp, #0x70\n    ret\n"
        ".section .s_ec,\"ax\"\n    mov w11, #2\n    b record\n"
        ".section .s_exit,\"ax\"\n    mov w11, #3\n    b record\n"
        ".section .s_press,\"ax\"\n    mov w11, #4\n    b record_all\n"
        ".section .s_rel,\"ax\"\n    mov w11, #5\n    b record_all\n"
        ".text\nrecord:\n"
        "    adrp x9, reached\n    str w11, [x9, :lo12:reached]\n"
        "    adrp x9, seen\n    add x9, x9, :lo12:seen\n"
        "    stp x19, x20, [x9, #32]\n    stp x21, x22, [x9, #48]\n    stp x23, x24, [x9, #64]\n"
        "    stp x25, x26, [x9, #80]\n    stp x27, x28, [x9, #96]\n    mov x10, sp\n    str x10, [x9, #112]\n"
        "    ret\n"
        "record_all:\n"            /* x11 is clobbered by the stub itself; x0..x10, x12..x17, x26, x29, sp kept */
        "    adrp x18, seen\n    add x18, x18, :lo12:seen\n"
        "    stp x0, x1, [x18, #128]\n    stp x2, x3, [x18, #144]\n    stp x4, x5, [x18, #160]\n"
        "    stp x6, x7, [x18, #176]\n    stp x8, x9, [x18, #192]\n    stp x10, x12, [x18, #208]\n"
        "    stp x13, x14, [x18, #224]\n    stp x15, x16, [x18, #240]\n    stp x17, x26, [x18, #256]\n"
        "    mov x10, sp\n    stp x29, x10, [x18, #272]\n"
        "    adrp x9, reached\n    str w11, [x9, :lo12:reached]\n"
        "    ret\n");

/* hold tracker trampoline: x0 = entry, x1 = w26 (press id), x2 = &held (x29) */
u64 hold_sp;
extern void hold_call(u64 entry, u64 w26, u64 held);
__asm__(".text\n.global hold_call\nhold_call:\n"
        "    stp x29, x30, [sp, #-0x30]!\n    stp x19, x26, [sp, #0x10]\n"
        "    mov x9, x0\n    mov x26, x1\n    mov x29, x2\n"
        "    mov x0, #0x100\n    mov x1, #0x101\n    mov x2, #0x102\n    mov x3, #0x103\n    mov x4, #0x104\n"
        "    mov x5, #0x105\n    mov x6, #0x106\n    mov x7, #0x107\n    mov x8, #0x108\n    mov x10, #0x10a\n"
        "    mov x12, #0x10c\n    mov x13, #0x10d\n    mov x14, #0x10e\n    mov x15, #0x10f\n    mov x16, #0x110\n"
        "    mov x17, #0x111\n"
        "    adrp x18, hold_sp\n    mov x19, sp\n    str x19, [x18, :lo12:hold_sp]\n"
        "    blr x9\n"
        "    ldp x19, x26, [sp, #0x10]\n    ldp x29, x30, [sp], #0x30\n    ret\n");
static volatile u32 held;
typedef void (*dial_fn)(s32 main, s32 sub, u32 flag);
static u64 dial_sp;
static int dial(s32 main, s32 sub, u32 flag) {
    sets = 0; multi = 0; reached = 0;
    __asm__ volatile("mov %0, sp" : "=r"(dial_sp));
    ((dial_fn)DIAL_ENTRY)(main, sub, flag);
    return reached == 1 && (u32)dial_seen[0] == (u32)main && (u32)dial_seen[1] == (u32)sub && dial_seen[2] == flag &&
           dial_seen[3] == dial_sp - 0x70;
}
static int regs_ok(void) {   /* x9 holds the entry address on the way in, so it is not compared */
    static const u64 want[] = {0x100, 0x101, 0x102, 0x103, 0x104, 0x105, 0x106, 0x107, 0x108};
    for (int i = 0; i < 9; i++) if (seen[16 + i] != want[i]) return 0;
    return seen[26] == 0x10a && seen[27] == 0x10c && seen[28] == 0x10d && seen[29] == 0x10e && seen[30] == 0x10f &&
           seen[31] == 0x110 && seen[32] == 0x111 && seen[34] == (u64)&held && seen[35] == hold_sp;
}
static int press(u32 id) { sets = 0; multi = 0; reached = 0; held = 0; hold_call(PRESS_ENTRY, id, (u64)&held);
                           return reached == 4 && held == id && seen[33] == id && regs_ok(); }
static int release(u32 id) { sets = 0; multi = 0; reached = 0; held = id; hold_call(RELEASE_ENTRY, 0x77, (u64)&held);
                             return reached == 5 && held == 0 && regs_ok(); }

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

static void reset(void) {
    val[MOVIE] = 0; val[AUTO] = 1; val[MAX] = 312; val[BUSY] = 0; val[MODE] = 0x1F; val[SWAP] = 0;
    val[MTYPE] = 0; val[MVAL] = 120; val[ISO] = 144; val[ISOTYPE] = 0; val[RECALL] = 0;
    sets = 0; reached = 0; unknown_get = 0; multi = 0;
    SWAP_FLAG = 0; SWAP_ISO = 0; ISO_INDEX = 0xEEEE; GUI_STATE = 0; RECALL_FLAG = 0;
    for (int i = 0; i < 40; i++) seen[i] = 0xDEAD;
    make_table();
}
static int free_dial(u32 easy, s32 sub, s32 main) {
    sets = 0; reached = 0;
    free_call(MS_ENTRY, easy, (u32)sub, (u32)main);
    return seen[0 + 4] == 0x1919 && seen[5] == 0x2020 && seen[6] == 0x2121 && seen[7] == 0x2222 && (u32)seen[8] == (u32)sub &&
           seen[9] == 0x2424 && (u32)seen[10] == (u32)main && seen[11] == 0x2626 && seen[12] == 0x2727 &&
           (u32)seen[13] == easy && seen[14] == tramp_sp;
}

int main_(void) {
    /* ---- ISO hold: edit the Auto ISO maximum through the ISO setting ---- */
    reset();
    check(press(5) && SWAP_FLAG == 1 && SWAP_ISO == 144 && val[ISO] == 312 && multi == 1 && multi_n == 1 &&
          multi_id[0] == 0x7000201 && multi_val[0] == 312 && ISO_INDEX == (u32)table_index_of(312) && sets == 0,
          "press, Auto ISO on: ISO 200 saved, ISO = maximum 25600 (index updated), stock store and registers kept");
    val[ISO] = 328; val[ISOTYPE] = 2;            /* stock dial: two clicks up while held */
    check(release(5) && SWAP_FLAG == 0 && sets == 1 && set_id[0] == 0x300060B && set_val[0] == 328 &&
          val[ISO] == 144 && multi == 1 && ISO_INDEX == (u32)table_index_of(144), "release: maximum = Hi 0.7, ISO back to 200");
    check(press(5) && val[ISO] == 328 && multi_n == 2 && multi_id[0] == 0x7000200 && multi_val[0] == 2 &&
          multi_id[1] == 0x7000201 && multi_val[1] == 328, "press again: the Hi maximum comes with its ISO type");
    check(release(5) && val[MAX] == 328 && val[ISO] == 144, "release without a turn: nothing changes");
    reset(); val[MAX] = 136;
    check(press(5) && val[ISO] == 144 && ISO_INDEX == (u32)table_index_of(144), "maximum on a disabled entry: next enabled entry up");
    reset(); val[MAX] = 400; check(press(5) && val[ISO] == 360, "maximum above the table: last entry");
    reset(); check(press(5), "press"); val[ISO] = 104;
    check(release(5) && val[MAX] == 120 && val[ISO] == 144, "turned below ISO 100: maximum clamped to ISO 100");
    reset(); val[ISO] = 120; check(press(5), "press (ISO 100 saved)"); val[AUTO] = 0; val[ISO] = 200;
    check(release(5) && SWAP_FLAG == 0 && sets == 0 && multi == 0 && val[ISO] == 200 && val[MAX] == 312,
          "Auto ISO switched off during the hold: ISO kept as set, maximum unchanged");
    reset(); val[AUTO] = 0; check(press(5) && SWAP_FLAG == 0 && multi == 0 && val[ISO] == 144, "Auto ISO off: no swap");
    check(release(5) && multi == 0 && sets == 0, "Auto ISO off: release does nothing");
    reset(); val[MOVIE] = 1; check(press(5) && SWAP_FLAG == 0 && multi == 0, "movie: no swap");
    reset(); val[RECALL] = 0x10; GUI_STATE = 0x27; check(press(5) && SWAP_FLAG == 0 && multi == 0, "recall editing (GUI state 0x27): no swap");
    reset(); val[RECALL] = 0x10; RECALL_FLAG = 1; check(press(5) && SWAP_FLAG == 0, "recall editing (flag): no swap");
    reset(); val[RECALL] = 0x10; check(press(5) && SWAP_FLAG == 1, "recall bit without its context: swap");
    reset(); val[RECALL] = 0x0F; GUI_STATE = 0x27; check(press(5) && SWAP_FLAG == 1, "GUI state 0x27 without the recall bit: swap");
    reset(); check(press(6) && SWAP_FLAG == 0 && multi == 0 && held == 6, "other held function: stock store only");
    reset(); check(press(5), "press"); val[ISO] = 320;
    check(release(6) && SWAP_FLAG == 1 && multi == 0 && sets == 0, "release of another held function: nothing");
    check(press(5) && val[MAX] == 320 && val[ISO] == 320 && SWAP_ISO == 144 && SWAP_FLAG == 1,
          "missed release, next press: maximum stored and ISO restored first, then swapped again");
    check(release(5) && val[ISO] == 144 && val[MAX] == 320, "then a normal release");
    /* ---- h2: Auto ISO toggled during the hold ---- */
    reset(); check(press(5) && val[ISO] == 312, "press (ISO 200 saved, maximum shown)");
    check(dial(0, 1, 1) && SWAP_FLAG == 0 && multi == 1 && val[ISO] == 144 && ISO_INDEX == (u32)table_index_of(144) &&
          sets == 0 && val[MAX] == 312, "sub dial during the hold: saved ISO back at once, swap cleared, maximum unchanged, stock runs");
    val[AUTO] = 0;                               /* the stock routine switched Auto ISO off */
    check(release(5) && multi == 0 && sets == 0 && val[ISO] == 144, "release afterwards: nothing more");
    reset(); check(press(5), "press"); val[ISO] = 320;
    check(dial(1, 0, 1) && SWAP_FLAG == 1 && multi == 0 && val[ISO] == 320, "main dial during the hold: untouched (stock steps the shown value)");
    check(release(5) && val[MAX] == 320 && val[ISO] == 144, "release: maximum stored as before");
    reset(); check(dial(0, -1, 0) && multi == 0 && sets == 0, "sub dial without a swap: stock only");
    reset(); check(dial(0, 0, 1) && multi == 0, "no delta: stock only");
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
