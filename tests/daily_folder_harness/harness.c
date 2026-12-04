/* Instruction-level test of the daily folder code ("Name folders by date"), h7: the check runs when the card is
 * mounted and, when the clock was not set yet at that moment, after the clock-set message.
 *
 * run.py loads the patch's GUI-area code and its records (month names, ON / OFF texts) from the built EG image at
 * their real addresses and passes DF_PRE = the target of the branch at the storage task's card-mount exit 0x4086405C,
 * DF_CLOCK = the target of the branch at the clock-set tail call 0x40CC8610, DF_TOGGLE = the action of the new Storage
 * folder row and DF_REFRESH = the page's refresh callback 4.  The stock routines they call, the storage loop's
 * continuation 0x408642D8 and the stock clock-set handler 0x40CC8040 are stubs at their real addresses (link.ld).
 * The pending flag is guest RAM 0xA10002F20.
 */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef unsigned long u64;
#define UART (*(volatile u32 *)0x09000000UL)
#define SWITCH (*(volatile u8 *)0xA03D5C029UL)
#define PENDING (*(volatile u8 *)0xA10002F20UL)
#define DONE (*(volatile u8 *)0xA10002F21UL)     /* h8: set by the first mount after power-on */
#define GUI_DONE (*(volatile u8 *)0xA10002F23UL) /* i1: set once the shooting-screen tick has run the check */
#define ST_MOUNT (*(volatile u8 *)0xA10002F24UL)
#define ST_CLOCK (*(volatile u8 *)0xA10002F25UL)
#define ST_GUI (*(volatile u8 *)0xA10002F26UL)
#define ON_TEXT ((volatile u8 *)0xA100038D0UL)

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
static void check(int ok, const char *name) {
    checks++; if (!ok) failures++;
    puts_(ok ? "PASS " : "FAIL "); puts_(name); putc_('\n');
}
static int eq(const u8 *a, const char *b, int n) { for (int i = 0; i < n; i++) if (a[i] != (u8)b[i]) return 0; return 1; }

/* ---- stubs ------------------------------------------------------------------------------------------------- */
static int clock_set, can_new, get_fail, seq;
static u16 year; static u8 month, day;
static u8 cur_name[6], set_name[6];
static u32 set_id, set_size, set_flag, set_calls, set_seq, get_id, get_size, new_calls, new_arg, new_seq;
static u32 sref_calls, sref_arg, sref_seq;
static u32 room_calls, room_seq;
static u32 refresh_calls, child_item, child_kind, text_slot, text_style, content_slot, content_calls; static void *refresh_ctx, *child_ctx, *content_obj;
static char text[16]; static void *child_ret; static void *redraw_arg; static u32 redraw_calls, redraw_after_text;
__attribute__((noinline, used)) u32 c_dt(void *base, u8 *out) {
    if (base) return 0xBAD;
    out[0] = year & 0xFF; out[1] = year >> 8; out[2] = month; out[3] = day; out[4] = 13; out[5] = 5; out[6] = 7;
    return clock_set;
}
__attribute__((noinline, used)) int c_get(u32 id, u8 *buf, u32 size) {
    get_id = id; get_size = size;
    if (get_fail) return -1;
    for (int i = 0; i < 6; i++) buf[i] = cur_name[i];
    return 0;
}
__attribute__((noinline, used)) int c_set(u32 id, const u8 *buf, u32 size, u32 flag) {
    set_id = id; set_size = size; set_flag = flag; set_calls++; set_seq = ++seq;
    for (int i = 0; i < 6; i++) set_name[i] = buf[i];
    return 0;
}
__attribute__((noinline, used)) u32 c_can(void) { return can_new; }
__attribute__((noinline, used)) void c_sref(u32 flags) { sref_calls++; sref_arg = flags; sref_seq = ++seq; }
__attribute__((noinline, used)) u32 c_new(u32 arg) { new_calls++; new_arg = arg; new_seq = ++seq; return 0x4320080; }
/* storage loop continuation (0x408642D8): df_mount ends with a plain branch there; return to the harness */
u64 back_to; static u32 clock_calls, clock_seq; static u64 clock_arg;
__attribute__((noinline, used)) void c_room(void) { room_calls++; room_seq = ++seq; }
u32 cont_hit; u64 cont_w0;     /* 1 = A (0x408642D8), 2 = B (0x408641D8, w0 = replayed load), 3 = C fall-through, 4 = C taken */
__attribute__((noinline, used)) void c_cont(u32 which, u64 w0) { cont_hit = which; cont_w0 = w0; room_calls++; room_seq = ++seq; }
__attribute__((noinline, used)) u64 c_clock(u64 arg) { clock_calls++; clock_arg = arg; clock_seq = ++seq; return 0xC10C; }
__attribute__((noinline, used)) u64 c_refresh(void *ctx) { refresh_calls++; refresh_ctx = ctx; return 0x5151; }
__attribute__((noinline, used)) void *c_child(void *ctx, u32 item, u32 kind) { child_ctx = ctx; child_item = item; child_kind = kind; return child_ret; }
__attribute__((noinline, used)) void c_text(const char *t, u32 slot, u32 style) {
    for (int i = 0; i < 15; i++) text[i] = t[i]; text[15] = 0; text_slot = slot; text_style = style;
}
__attribute__((noinline, used)) void c_content(void *obj, u32 slot) { content_obj = obj; content_slot = slot; content_calls++; }
__attribute__((noinline, used)) u64 c_redraw(void *st) { redraw_arg = st; redraw_calls++; redraw_after_text = content_calls; return 0x7777; }
__asm__(".section .s_dt,\"ax\"\n    b c_dt\n"
        ".section .s_get,\"ax\"\n    b c_get\n"
        ".section .s_set,\"ax\"\n    b c_set\n"
        ".section .s_can,\"ax\"\n    b c_can\n"
        ".section .s_sref,\"ax\"\n    b c_sref\n"
        ".section .s_new,\"ax\"\n    b c_new\n"
        ".section .s_room,\"ax\"\n    bl c_room\n    adrp x9, back_to\n    ldr x30, [x9, :lo12:back_to]\n    ret\n"
        ".section .s_clock,\"ax\"\n    b c_clock\n"
        ".section .s_cb,\"ax\"\n    mov x1, x0\n    mov w0, #2\n    b cont_ret\n"
        ".section .s_cc0,\"ax\"\n    mov w0, #3\n    b cont_ret\n"
        ".section .s_cc1,\"ax\"\n    mov w0, #4\n    b cont_ret\n"
        ".text\ncont_ret:\n    bl c_cont\n    adrp x9, back_to\n    ldr x30, [x9, :lo12:back_to]\n    ldr x9, [x9, :lo12:back_to]\n"
        "    adrp x10, saved_sp\n    ldr x10, [x10, :lo12:saved_sp]\n    mov sp, x10\n    ret\n"
        ".section .s_refresh,\"ax\"\n    b c_refresh\n"
        ".section .s_child,\"ax\"\n    b c_child\n"
        ".section .s_text,\"ax\"\n    b c_text\n"
        ".section .s_content,\"ax\"\n    b c_content\n"
        ".section .s_redraw,\"ax\"\n    b c_redraw\n"
        ".text\n");

/* mount_call: enter df_mount by a branch (as the storage loop does), come back through the loop continuation stub */
/* mount_call2(entry, w21, w0 slot): a frame whose [sp + 0x24] holds the value path B's replayed load reads, w21 for C */
extern void mount_call(u64 entry);
extern void mount_call2(u64 entry, u64 w21, u32 slot);
u64 saved_sp;
__asm__(".text\n.global mount_call\nmount_call:\n    stp x19, x30, [sp, #-16]!\n    adrp x9, back_to\n    adr x10, 1f\n"
        "    str x10, [x9, :lo12:back_to]\n    br x0\n1:  ldp x19, x30, [sp], #16\n    ret\n"
        ".global mount_call2\nmount_call2:\n    stp x21, x30, [sp, #-16]!\n    sub sp, sp, #0x40\n    str w2, [sp, #0x24]\n"
        "    mov x21, x1\n    adrp x9, back_to\n    adr x10, 2f\n    str x10, [x9, :lo12:back_to]\n"
        "    adrp x9, saved_sp\n    mov x10, sp\n    str x10, [x9, :lo12:saved_sp]\n    br x0\n"
        "2:  add sp, sp, #0x40\n    ldp x21, x30, [sp], #16\n    ret\n");
typedef u64 (*clock_fn)(u64 arg);
#define CLOCK ((clock_fn)DF_CLOCK)
typedef u64 (*cb_fn)(void *ctx);
#define TOGGLE ((cb_fn)DF_TOGGLE)
#define REFRESH ((cb_fn)DF_REFRESH)


/* ---- h9 bank carry: the stock item copy 0x410161F0, slot lookup 0x410157E0 and the notice handler body (after its
   replayed first instruction, 0x408703B8) are stubs; slot memory is harness arrays (slots 0 live, 1..4 banks A..D) */
static u8 m120b[5][4], m1ac6[5][4], moth[5][4];
static u32 icopy_calls, icopy_src, icopy_dst, icopy_id, icopy_ret = 1, slot_fail = 99, nbody_calls; static u32 *icopy_chg; static void *nbody_x1;
static u8 *slot_of(u32 slot, u32 id) {
    u32 k = id & 0xFFFFFF;
    if (slot > 4) return 0;
    return k == 0x120B ? m120b[slot] : k == 0x1AC6 ? m1ac6[slot] : moth[slot];
}
__attribute__((noinline, used)) u32 c_icopy(u32 src, u32 dst, u32 id, u32 *chg) {
    icopy_calls++; icopy_src = src; icopy_dst = dst; icopy_id = id; icopy_chg = chg;
    if (icopy_ret & 1) slot_of(dst, id)[0] = slot_of(src, id)[0];
    if (chg) *chg = 0x55;
    return icopy_ret;
}
__attribute__((noinline, used)) u32 c_slot(u32 slot, u32 id, u8 **out) {
    if (slot == slot_fail) return 0;
    *out = slot_of(slot, id);
    return 1;
}
__attribute__((noinline, used)) u32 c_nbody(u64 x0, void *x1) { nbody_calls++; nbody_x1 = x1; (void)x0; return 0x77; }
static u32 tick_calls; static u64 tick_x0, tick_x1;
__attribute__((noinline, used)) u32 c_tickbody(u64 x0, u64 x1) { tick_calls++; tick_x0 = x0; tick_x1 = x1; return 0x99; }
typedef u32 (*tick_fn)(u64, u64);
__asm__(".section .s_icopy,\"ax\"\n    b c_icopy\n"
        ".section .s_slot,\"ax\"\n    b c_slot\n"
        ".section .s_nbody,\"ax\"\n    ldr x22, [sp], #0x30\n    b c_nbody\n"
        ".section .s_tick,\"ax\"\n    ldr x20, [sp], #0x20\n    b c_tickbody\n"
        ".text\n");
#define SWITCHED (*(volatile u8 *)0xA10002F22UL)
typedef u32 (*copy_fn)(u32, u32, u32, u32 *);
typedef u32 (*notice_fn)(u64, void *);
static void fill(u8 m[5][4], u8 base) { for (int s = 0; s < 5; s++) for (int i = 0; i < 4; i++) m[s][i] = (u8)(base + 16 * s + i); }
/* one card mount: returns 1 when the storage loop continued */
static int release(u8 sw, int set, u16 y, u8 mo, u8 d, const char *name, int can) {
    SWITCH = sw; clock_set = set; year = y; month = mo; day = d; can_new = can; get_fail = 0; PENDING = 0; DONE = 0;   /* each case = a fresh power-on */
    for (int i = 0; i < 6; i++) { cur_name[i] = (u8)name[i]; set_name[i] = 0xEE; }
    set_calls = new_calls = room_calls = sref_calls = clock_calls = 0; seq = 0; new_arg = 0xEEEE; set_id = set_size = set_flag = 0; sref_arg = 0;
    mount_call(DF_PRE);
    return room_calls == 1 && clock_calls == 0;
}
static int changed_to(const char *want) {
    return set_calls == 1 && set_id == 0x2000600 && set_size == 6 && set_flag == 1 && eq(set_name, want, 6) &&
           new_calls == 0 && sref_calls == 1 && sref_arg == 0x10 && set_seq < sref_seq &&      /* i1: rename only */
           (room_seq == 0 || sref_seq < room_seq) && get_id == 0x2000600 && get_size == 6;
}
static int unchanged(void) { return set_calls == 0 && new_calls == 0 && sref_calls == 0; }

int main_(void) {
    static const char *months[12] = {"JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"};
    /* switch off: the stock check only */
    check(release(0, 1, 2026, 11, 28, "NCZ_8", 1) && unchanged() && PENDING == 0, "switch off: back to the storage loop only");
    check(release(2, 1, 2026, 11, 28, "NCZ_8", 1) && unchanged(), "switch byte 2 (bit 0 clear): off");
    /* on */
    check(release(1, 1, 2026, 11, 28, "NCZ_8", 1) && changed_to("NOV28\0"), "card mounted, new day: name NOV28, storage name cache refreshed, next folder, then the storage loop");
    check(release(1, 1, 2026, 11, 28, "NOV28", 1) && unchanged(), "same day: nothing changes");
    check(release(1, 1, 2026, 11, 29, "NOV28", 1) && changed_to("NOV29\0"), "next day: NOV29");
    check(release(1, 1, 2026, 11, 28, "NOV2X", 1) && changed_to("NOV28\0"), "fifth character differs: change");
    check(release(1, 1, 2026, 11, 28, "XOV28", 1) && changed_to("NOV28\0"), "first character differs: change");
    check(release(1, 1, 2027, 11, 28, "NOV28", 1) && unchanged(), "same day of another year: name already NOV28 (no year in five characters)");
    check(release(3, 1, 2026, 1, 1, "DEC31", 1) && changed_to("JAN01\0"), "switch byte 3 (bit 0 set): on; JAN01");
    check(release(1, 0, 2026, 11, 28, "NCZ_8", 1) && unchanged() && PENDING == 1, "clock not set: nothing changes, pending");
    check(release(1, 1, 2026, 11, 28, "NCZ_8", 0) && changed_to("NOV28\0"), "i1: renamed whatever the folder number (rename only, number kept)");
    SWITCH = 1; clock_set = 1; month = 11; day = 28; can_new = 1; get_fail = 1; set_calls = new_calls = room_calls = 0;
    PENDING = 0; DONE = 0; mount_call(DF_PRE);
    check(set_calls == 0 && new_calls == 0 && room_calls == 1 && PENDING == 0, "folder name unreadable: nothing changes");
    /* clock not set at the card mount: pending, then the clock-set message runs the check after the stock handler */
    check(release(1, 0, 2026, 12, 4, "NCZ_8", 1) && unchanged() && PENDING == 1, "card mounted before the clock: nothing yet, check pending");
    clock_set = 1; seq = 0; room_seq = 0;
    u64 cr = CLOCK(0xABCD);
    check(clock_calls == 1 && clock_arg == 0xABCD && cr == 0xC10C && PENDING == 0 && changed_to("DEC04\0") && clock_seq < set_seq,
          "clock set: stock handler first (argument, result kept), then the pending check: DEC04");
    set_calls = new_calls = sref_calls = clock_calls = 0; get_id = 0;
    cr = CLOCK(0x1111);
    check(clock_calls == 1 && cr == 0xC10C && unchanged() && get_id == 0, "clock set again, nothing pending: stock handler only");
    PENDING = 1; SWITCH = 0; get_id = 0;
    cr = CLOCK(0x2222);
    check(PENDING == 0 && unchanged() && get_id == 0 && cr == 0xC10C, "pending but switched off meanwhile: flag cleared, nothing changes");
    check(release(0, 0, 2026, 12, 4, "NCZ_8", 1) && PENDING == 0, "switch off and no clock at the mount: nothing pending");
    /* the other two card-mount paths: same check, their own replayed instruction */
    release(0, 1, 2026, 12, 4, "NCZ_8", 1);
    SWITCH = 1; seq = 0; room_seq = 0; set_calls = new_calls = sref_calls = 0; cont_hit = 0; DONE = 0;
    mount_call2(DF_MOUNT_B, 0, 0x5A5A1234);
    check(cont_hit == 2 && (u32)cont_w0 == 0x5A5A1234 && changed_to("DEC04\0"), "path B: check, then the replayed ldr w0, [sp, #0x24]");
    for (int i = 0; i < 6; i++) cur_name[i] = (u8)"NCZ_8"[i];
    seq = 0; room_seq = 0; set_calls = new_calls = sref_calls = 0; cont_hit = 0; DONE = 0;
    mount_call2(DF_MOUNT_C, 0, 0);
    check(cont_hit == 3 && changed_to("DEC04\0"), "path C, w21 = 0: check, then falls through (0x4086AAE0)");
    seq = 0; room_seq = 0; set_calls = new_calls = sref_calls = 0; cont_hit = 0; DONE = 0;
    mount_call2(DF_MOUNT_C, 7, 0);
    check(cont_hit == 4, "path C, w21 != 0: branch taken (0x4086AAF8)");
    SWITCH = 0; cont_hit = 0; set_calls = 0; DONE = 0;
    mount_call2(DF_MOUNT_B, 0, 0x77);
    check(cont_hit == 2 && (u32)cont_w0 == 0x77 && set_calls == 0, "path B, switch off: replayed instruction only");
    /* h8: only the first card mount after power-on runs the check */
    check(release(1, 1, 2026, 12, 4, "NCZ_8", 1) && changed_to("DEC04\0") && DONE == 1, "first mount after power-on: check runs, done byte set");
    day = 5; seq = 0; room_seq = 0; set_calls = new_calls = sref_calls = room_calls = 0; get_id = 0;
    mount_call(DF_PRE);
    check(unchanged() && room_calls == 1 && get_id == 0 && DONE == 1, "later mount (card inserted), new day: no check, back to the storage loop");
    cont_hit = 0; set_calls = 0; get_id = 0;
    mount_call2(DF_MOUNT_B, 0, 0x3C3C);
    check(cont_hit == 2 && (u32)cont_w0 == 0x3C3C && set_calls == 0 && get_id == 0, "later mount, path B: replayed instruction only");
    cont_hit = 0; mount_call2(DF_MOUNT_C, 0, 0);
    int c3 = cont_hit; cont_hit = 0; mount_call2(DF_MOUNT_C, 5, 0);
    check(c3 == 3 && cont_hit == 4 && set_calls == 0 && get_id == 0, "later mount, path C: replayed cbnz only (both ways)");
    check(release(0, 1, 2026, 12, 4, "NCZ_8", 1) && unchanged() && DONE == 1, "switch off at the first mount: done anyway");
    SWITCH = 1; set_calls = room_calls = 0; get_id = 0; mount_call(DF_PRE);
    check(unchanged() && room_calls == 1 && get_id == 0, "switched on after power-on: nothing until the next power-on");
    check(release(1, 0, 2026, 12, 4, "NCZ_8", 1) && PENDING == 1 && DONE == 1, "first mount before the clock: pending, done");
    PENDING = 0; clock_set = 1; set_calls = room_calls = 0; get_id = 0; mount_call(DF_PRE);
    check(unchanged() && PENDING == 0 && get_id == 0, "later mount while waiting for the clock: no second check, nothing pending again");
    int all = 1;
    for (int m = 1; m <= 12; m++) {
        static const u8 days[] = {1, 9, 10, 19, 20, 29, 30, 31};
        for (unsigned k = 0; k < sizeof days; k++) {
            char want[6] = {months[m - 1][0], months[m - 1][1], months[m - 1][2], (char)('0' + days[k] / 10), (char)('0' + days[k] % 10), 0};
            if (!(release(1, 1, 2026, m, days[k], "NCZ_8", 1) && changed_to(want))) all = 0;
        }
    }
    check(all, "names for every month and days 01 09 10 19 20 29 30 31");
    check(release(1, 1, 2026, 0, 5, "NCZ_8", 1) && unchanged(), "month 0 ignored");
    check(release(1, 1, 2026, 13, 5, "NCZ_8", 1) && unchanged(), "month 13 ignored");
    check(release(1, 1, 2026, 5, 0, "NCZ_8", 1) && unchanged(), "day 0 ignored");
    check(release(1, 1, 2026, 5, 32, "NCZ_8", 1) && unchanged(), "day 32 ignored");
    /* the row: toggle and value text (an action gets a context holding the state record; callbacks get the state) */
    static u8 page_ctx[16], child_obj[16];
    static void *action_ctx[2]; action_ctx[0] = page_ctx;
    SWITCH = 0; child_ret = child_obj; refresh_calls = content_calls = redraw_calls = 0; text[0] = 0;
    u64 r = TOGGLE(action_ctx);
    check(SWITCH == 1 && refresh_calls == 1 && refresh_ctx == page_ctx, "OK on the row: OFF -> ON, stock refresh with the state");
    check(child_ctx == page_ctx && child_item == 0x35BC && child_kind == 0x4BA7 && eq((u8 *)text, "ON\0", 3) &&
          text_slot == 2 && text_style == 4 && content_obj == child_obj && content_slot == 2 && content_calls == 1, "row text ON (slot 2)");
    check(redraw_calls == 1 && redraw_arg == page_ctx && redraw_after_text == 1 && r == 0x7777, "then the stock page redraw of the state");
    SWITCH = 3;
    TOGGLE(action_ctx);
    check(SWITCH == 2 && eq((u8 *)text, "OFF\0", 4) && redraw_calls == 2, "OK again: ON -> OFF, other bits kept, text OFF");
    content_calls = 0; refresh_calls = 0;
    r = REFRESH(0);
    check(refresh_calls == 1 && content_calls == 0 && r == 0x5151, "refresh without a page: stock refresh only");
    child_ret = 0;
    REFRESH(page_ctx);
    check(content_calls == 0, "row not on the page: no text");

    /* ---- h9: carrier padding follows the bank copies; date check after a shooting menu bank switch ---- */
    {
        copy_fn COPY = (copy_fn)BC_COPY; notice_fn NOTICE = (notice_fn)BC_NOTICE;
        u32 chg = 0;
        fill(m120b, 0x10); fill(m1ac6, 0x80); fill(moth, 0x40); SWITCHED = 0;
        u32 r = COPY(0, 2, 0x700120B, &chg);
        check(r == 1 && icopy_calls == 1 && icopy_src == 0 && icopy_dst == 2 && icopy_id == 0x700120B && icopy_chg == &chg && chg == 0x55,
              "item copy: the stock copy runs first with the caller's arguments, its result returned");
        check(m120b[2][0] == 0x10 && m120b[2][1] == 0x11 && m120b[2][2] == 0x10 + 32 + 2 && m120b[2][3] == 0x10 + 32 + 3 && m120b[0][1] == 0x11,
              "0x120B (folder-by-date switch) live -> bank B: value + padding byte 1 only");
        r = COPY(3, 0, 0x4001AC6, &chg);
        check(r == 1 && m1ac6[0][0] == 0x80 + 48 && m1ac6[0][1] == 0x80 + 49 && m1ac6[0][2] == 0x80 + 50 && m1ac6[0][3] == 0x80 + 51 && m1ac6[3][1] == 0x80 + 49,
              "0x1AC6 (custom frame) bank C -> live: value + padding bytes 1..3");
        r = COPY(1, 0, 0x7001209, &chg);
        check(r == 1 && moth[0][0] == 0x40 + 16 && moth[0][1] == 0x41 && moth[0][2] == 0x42 && moth[0][3] == 0x43, "another item: stock copy only");
        fill(m120b, 0x10); icopy_ret = 0;
        r = COPY(0, 1, 0x700120B, &chg);
        check(r == 0 && m120b[1][1] == 0x10 + 16 + 1, "stock copy failed: nothing carried, result 0");
        icopy_ret = 1; slot_fail = 4;
        r = COPY(0, 4, 0x4001AC6, &chg);
        check(r == 1 && m1ac6[4][1] == 0x80 + 64 + 1, "destination slot lookup fails: nothing carried");
        slot_fail = 99;
        icopy_ret = 3; fill(m1ac6, 0x80);
        r = COPY(0, 1, 0x4001AC6, &chg);
        check(r == 3 && m1ac6[1][1] == 0x81, "stock result bit 0 set with other bits: carried, result passed unchanged");
        icopy_ret = 1;
        check(SWITCHED == 0, "no folder name copied yet: no bank switch noted");
        COPY(0, 1, 0x2000600, &chg);
        check(SWITCHED == 0, "folder name stored into a bank (live -> A): no switch noted");
        COPY(2, 0, 0x2000600, &chg);
        check(SWITCHED == 1, "folder name loaded from a bank (B -> live): bank switch noted");
        SWITCHED = 0; icopy_ret = 0; COPY(2, 0, 0x2000600, &chg);
        check(SWITCHED == 0, "folder name load failed: not noted");
        icopy_ret = 1;
        /* the storage notice after the switch: date check when the switch was noted and the notice carries the name */
        static u32 batch[2 + 2 * 3];
        batch[0] = 0; batch[1] = 3; batch[2] = 0x2000602; batch[3] = 1; batch[4] = 0x6000689; batch[5] = 2; batch[6] = 0x2000600; batch[7] = 3;
        SWITCH = 1; clock_set = 1; year = 2026; month = 12; day = 4; can_new = 1; get_fail = 0;
        for (int i = 0; i < 6; i++) cur_name[i] = (u8)"NCZ_8"[i];
        set_calls = new_calls = sref_calls = 0; seq = 0; room_seq = 0; nbody_calls = 0; SWITCHED = 1;
        r = NOTICE(0x1234, batch);
        check(r == 0x77 && nbody_calls == 1 && nbody_x1 == batch && changed_to("DEC04\0") && SWITCHED == 0,
              "notice after a bank switch, folder name in it: stock handler first, then the date check (DEC04), flag cleared");
        set_calls = new_calls = sref_calls = 0; nbody_calls = 0; get_id = 0;
        r = NOTICE(0x1234, batch);
        check(r == 0x77 && nbody_calls == 1 && unchanged() && get_id == 0, "next notice, no switch noted: stock handler only");
        batch[6] = 0x2000601; SWITCHED = 1; get_id = 0;
        r = NOTICE(0x1234, batch);
        check(r == 0x77 && unchanged() && get_id == 0 && SWITCHED == 1, "switch noted but the notice has no folder name: no check, flag kept");
        batch[1] = 0; r = NOTICE(0x1234, batch);
        check(r == 0x77 && unchanged() && SWITCHED == 1, "empty notice: no check");
        batch[1] = 3; batch[6] = 0x2000600; SWITCH = 0; get_id = 0;
        r = NOTICE(0x1234, batch);
        check(unchanged() && SWITCHED == 0 && get_id == 0, "bank switched to a bank with the switch off: flag cleared, nothing changes");
        SWITCH = 1; SWITCHED = 1; for (int i = 0; i < 6; i++) cur_name[i] = (u8)"DEC04"[i];
        set_calls = new_calls = sref_calls = 0;
        r = NOTICE(0x1234, batch);
        check(unchanged() && SWITCHED == 0, "new bank already on today's name: nothing changes");
        /* a bank switch end to end: store live -> A, load B -> live, then the notice */
        fill(m120b, 0); fill(m1ac6, 0); m120b[0][1] = 1; m1ac6[0][1] = 4; m1ac6[0][2] = 5; m1ac6[0][3] = 3; m120b[2][1] = 0; m1ac6[2][1] = 0; m1ac6[2][2] = 0; m1ac6[2][3] = 0;
        for (int i = 0; i < 4; i++) { m120b[1][i] = 0xEE; m1ac6[1][i] = 0xEE; }
        COPY(0, 1, 0x700120B, &chg); COPY(0, 1, 0x4001AC6, &chg); COPY(2, 0, 0x700120B, &chg); COPY(2, 0, 0x4001AC6, &chg);
        check(m120b[1][1] == 1 && m1ac6[1][1] == 4 && m1ac6[1][2] == 5 && m1ac6[1][3] == 3 && m120b[0][1] == 0 && m1ac6[0][1] == 0 && m1ac6[0][3] == 0,
              "A -> B: A keeps switch ON + frame 4/5/3, live now B's (OFF, default frame)");
        COPY(0, 2, 0x700120B, &chg); COPY(0, 2, 0x4001AC6, &chg); COPY(1, 0, 0x700120B, &chg); COPY(1, 0, 0x4001AC6, &chg);
        check(m120b[0][1] == 1 && m1ac6[0][1] == 4 && m1ac6[0][2] == 5 && m1ac6[0][3] == 3, "B -> A: A's settings back in live");
    }

    /* ---- i1: status codes of the startup checks, the shooting-screen tick check and the row readout ---- */
    {
        tick_fn TICK = (tick_fn)BC_TICK;
        release(1, 1, 2026, 12, 4, "NCZ_8", 1);
        check(ST_MOUNT == 6, "card-mount check status: 6 renamed");
        release(1, 1, 2026, 12, 4, "DEC04", 1);
        check(ST_MOUNT == 5, "status 5: already today's name");
        release(0, 1, 2026, 12, 4, "NCZ_8", 1);
        check(ST_MOUNT == 1, "status 1: switch off");
        release(1, 0, 2026, 12, 4, "NCZ_8", 1);
        check(ST_MOUNT == 2 && PENDING == 1, "status 2: clock not set (pending)");
        clock_set = 1; set_calls = new_calls = sref_calls = 0; seq = 0; room_seq = 0;
        CLOCK(0x5555);
        check(ST_CLOCK == 6 && changed_to("DEC04\0"), "clock-set check status: 6 renamed");
        release(1, 1, 2026, 13, 4, "NCZ_8", 1);
        check(ST_MOUNT == 3, "status 3: date out of range");
        SWITCH = 1; clock_set = 1; month = 12; day = 4; get_fail = 1; DONE = 0; PENDING = 0; mount_call(DF_PRE);
        check(ST_MOUNT == 4, "status 4: folder name unreadable");
        get_fail = 0;
        /* first shooting-screen tick after power-on */
        GUI_DONE = 0; ST_MOUNT = 0; ST_CLOCK = 0; ST_GUI = 0; for (int i = 0; i < 8; i++) ON_TEXT[i] = 0xEE;
        SWITCH = 1; clock_set = 1; year = 2026; month = 12; day = 4;
        for (int i = 0; i < 6; i++) cur_name[i] = (u8)"DEC03"[i];
        set_calls = new_calls = sref_calls = 0; seq = 0; room_seq = 0; tick_calls = 0;
        u32 r = TICK(0x1234, 0x5678);
        check(r == 0x99 && tick_calls == 1 && tick_x0 == 0x1234 && tick_x1 == 0x5678 && changed_to("DEC04\0") && ST_GUI == 6 && GUI_DONE == 1,
              "first tick: date check (renamed DEC03 -> DEC04), then the stock tick with its arguments");
        check(ON_TEXT[2] == ' ' && ON_TEXT[3] == '0' && ON_TEXT[4] == '0' && ON_TEXT[5] == '6' && ON_TEXT[6] == 0 && ON_TEXT[7] == 0xEE,
              "readout: ON text becomes ON 006 (mount, clock, tick)");
        set_calls = 0; get_id = 0; tick_calls = 0;
        r = TICK(1, 2);
        check(r == 0x99 && tick_calls == 1 && set_calls == 0 && get_id == 0, "later ticks: stock tick only");
        GUI_DONE = 0; clock_set = 0; ST_MOUNT = 2; ST_CLOCK = 0; get_id = 0; set_calls = 0;
        TICK(0, 0);
        check(ST_GUI == 2 && GUI_DONE == 0 && set_calls == 0 && ON_TEXT[3] == '2' && ON_TEXT[5] == '2', "tick before the clock: status 2, tried again next tick");
        clock_set = 1; for (int i = 0; i < 6; i++) cur_name[i] = (u8)"NCZ_8"[i];
        set_calls = new_calls = sref_calls = 0; seq = 0; room_seq = 0;
        TICK(0, 0);
        check(changed_to("DEC04\0") && ST_GUI == 6 && GUI_DONE == 1, "next tick with the clock set: renamed, done");
        GUI_DONE = 0; SWITCH = 0; set_calls = 0; TICK(0, 0);
        check(ST_GUI == 1 && GUI_DONE == 1 && set_calls == 0, "tick with the switch off: status 1, done");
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
