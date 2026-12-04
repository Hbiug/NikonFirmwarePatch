#!/usr/bin/env python3
"""Independent check of a bankmode.py output against the official C 3.11 package.

Reads both packages with the toolkit's reader only (not the builder), then verifies:
  * the package envelope, CRCs, SHA-1, unchanged modules and the EG module name/version identity;
  * every byte that differs from stock lies inside a window this patch is allowed to touch;
  * the data-store copy routine's first word is now one branch into the new code, and that code
    (re)executes the displaced instruction;
  * every branch in the new code lands inside the new code or on a known stock address;
  * the two dispatcher call sites (link banks) are now `bl`s into wrappers that call exactly the stock thunk, the
    transaction append and the other bank switch, and fall back to a tail call of the stock thunk.
"""
import argparse
import binascii
import json
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
from z8prores.package import Package, require, require_official_input, sha
from z8prores import menu as pm

BASE = pm.BASE
CODE_REGION_END = 0x14E4000
COPY_API_OFF = 0x41013A14 - BASE
MENU_SITE, CUSTOM_SITE = 0x410EA9CC, 0x410EAE38
MENU_THUNK, CUSTOM_THUNK = 0x410E958C, 0x410E9934
S_MENU, S_CUSTOM, TXN_SET, SET_ITEM = 0x410DD1EC, 0x410DE050, 0x410E9318, 0x410D61D0
DISPATCHER, REL_MODE, REL_SUB = 0x410EA70C, 0x6000108, 0x600010A
POST_COMMIT = 0x410DC874
BKT_HANDLER = 0x40D4D680
SETUP_ROWS, SETUP_EVPTR = 0x43D596D8 - BASE, 0x43D59E68 - BASE
SETUP_CALLBACKS = 0xA028ECA70 - 0xA02808000 + 0x4B13000
N_TEXTS, TEXT_SLOT = 6, 16
# focus shift end point (b8)
FS_HIDE_SITES = (0x405EF0F4, 0x405EF110)
FS_FRAME_SITE, FS_START_SITE = 0x40FCEA2C, 0x40FB3B64
FS_ROWS, FS_EVPTR = 0x43DF8EF0 - BASE, 0x43DF90D8 - BASE
FS_CALLBACKS = 0xA028E8060 - 0xA02808000 + 0x4B13000
FS_TEXTS = (b'SET', b'OFF', b'--', b'~%d', b'%d')
FS_STOCK_CALLS = {0x40EC4544, 0x40C78518, 0x40C790DC, 0x40DB47F0, 0x40DB76B0, 0x40DB3F90, 0x4127D850, 0x403AF870,
                  0x40399EF0, 0x405EF210, 0x403B26C0, 0x4039E810, 0x405F6A68, 0x403F621C, 0x40FBC66C,
                  0x4109E130}
SL_ARROWS = 0x405F6A64
# c5..c7: focus shift rows shown and reordered, end point sub-page, second code block in the GUI area
FS_ORDER = (0, 1, 2, 3, 5, 6, 4, 7, 8, 9, 10)
FS_GUI_END = 0x8A2F00
LENS_STOCK_CALLS = {0x4109E130, 0x4127D850}          # lens parameter getter, sprintf
# c8: the i menu's focus shift item starts the series (handler case 0x4044F2C8; photo shooting menu row disarms)
IM_SITE, IM_SITE_STOCK, IM_RESUME = 0x4044F2C8, 0x52801620, 0x4044F2DC
FS_MENU_TABLE, FS_OPEN, FS_START, FS_BUSY = 0x43E26400, 0x405EF0B4, 0x405EF5E4, 0x403971AC
FS_ARM = 0xA10002F02
MENU_EV_ENTRY, MENU_EV_STOCK, MENU_TOP = 0x42B086D8 + 8 * 0xA, 0x40508260, 0x403DBDB4   # menu app event 0xA case
# d0 (c10): "Custom frame" photo grid (value 9): picker row, parameter page in state 0xB6, grid drawing hook
CF_AREA = (0x8A3000, 0x8A4000)
# e0: interval timer below 1 s: word edits (site -> (stock, new)) and the three branches to the guard code
IV_WORDS = {0x405EB7F8: (0x528000AA, 0x5280002A), 0x405EBB14: (0x7100155F, 0x52807D11),
            0x405EBB28: (0x1A9F01A8, 0x1B11B588), 0x405EBB34: (0x3400010A, 0xD503201F),
            0x405F5008: (0x7100151F, 0x2A030049), 0x405F500C: (0x54000101, 0x35000109),
            0x405F5018: (0xF2C00001, 0x7100291F), 0x405F501C: (0x528000A4, 0x2A0803E4),
            0x405F5024: (0xF2E00001, 0x5400004A), 0x40FB2220: (0x35000128, 0x14000009)}
IV_HOOKS = {0x40FBDEFC: (0xCB080008, {0x40FBDF00, 0x40FBDF64}), 0x40FBDF5C: (0x528000A9, {0x40FBDF64}),
            0x40FCAD3C: (0xCB09010A, {0x40FCAD40, 0x40FCAD8C})}
IV_BLOCK = 0xA03BC7620
GRID_SITE, GRID_NEXT, GRID_RECT = 0x4046B0CC, 0x4046B0D0, 0x4046B39C
PICK_PAGE_PTR = pm.STATE_TABLE + pm.STATE_SIZE * 0x1C4 + 0x50
PICK_CALLBACKS = 0xA028EA950 - 0xA02808000 + 0x4B13000
PICK_ENTRY, PICK_OK = 0x405225F8, 0x4052B1D0
CF_RAM, CF_STORE = 0xA10002F04, 0xA03D6DD51
PICK_LOADS = {0x40522794: 0xD29A2695, 0x40522798: 0xF2A85615, 0x405227A0: 0x528000A1,     # names: x21 / count 5
              0x405226DC: 0xD29A1A94, 0x405226E4: 0xF2A85614, 0x40522704: 0x321E07E1}     # pictures: x20 / count 12
CF_TEXTS = (b'%d.%02dx', b'<%d.%02dx>', b'%d', b'< %d >')
CF_STOCK_CALLS = {GRID_NEXT, GRID_RECT, 0x4127D850, 0x403AE0F8, 0x403B0048, 0x403B00B8, 0x403B1B74, 0x403B1B8C,
                  0x403B1BA4, 0x403EC398, 0x403EC39C, 0x403B26C0, PICK_ENTRY}
# g0 / h6: one folder per day: capture file-creation wrapper entry -> df_file (h6; g0..h5 hooked the release
# folder-check calls, which a normal shot does not reach); Storage folder page (state 0x1E) fourth row
DF_OLD_SITES = (0x40F97064, 0x40F9726C, 0x40FB3D30)
DF_FILE_SITE, DF_FILE_STOCK = 0x40F82730, 0xD10103FF   # h6 site, stock again in h7
# h7: card mounted (storage task, after unlock: `b 0x408642D8`) -> df_mount; clock-set tail call -> df_clock
DF_MOUNT_SITE, DF_MOUNT_STOCK, DF_MOUNT_BACK = 0x4086405C, 0x1400009F, 0x408642D8
DF_MOUNT_B, DF_MOUNT_B_STOCK = 0x408641D4, 0xB94027E0           # ldr w0, [sp, #0x24]
DF_MOUNT_C, DF_MOUNT_C_STOCK, DF_MOUNT_C_TAKEN = 0x4086AADC, 0x350000F5, 0x4086AAF8   # cbnz w21, 0x4086aaf8
DF_CLOCK_SITE, DF_CLOCK_STOCK, F_CLOCK_SET = 0x40CC8610, 0x17FFFE8C, 0x40CC8040
DF_PENDING = 0xA10002F20
DF_DONE = DF_PENDING + 1      # h8: set by the first card mount after power-on; later mounts skip the check
F_ROOM, F_CAN_NEW, F_NEW_FOLDER, F_DATETIME = 0x4086A0CC, 0x4086A048, 0x40869F64, 0x40CC7B64
F_GET_BYTES, F_SET_BYTES = 0x41012D68, 0x4101320C
F_STORAGE_REFRESH = 0x408643D4
DF_REFRESH_STOCK, DF_RAM, DF_FILE, DF_ITEM, DF_NAME_ID = 0x40602C94, 0xA03D5C029, 0x44187502, 0x35BC, 0x2000600
DF_PAGE_PTR = pm.STATE_TABLE + pm.STATE_SIZE * 0x1E + 0x50
DF_CALLBACK = 0xA028E68A0 - 0xA02808000 + 0x4B13000 + 32
DF_PAGE_STOCK = 0xA028CC610
F_REDRAW = 0x403B26C0
DF_MONTHS = b'JANFEBMARAPRMAYJUNJULAUGSEPOCTNOVDEC'
SL_LAYOUT_EDITS = {0x43DF951C: 4, 0x43DF9534: 8, 0x43DF9560: 4, 0x43DF9578: 8, 0x43DF9754: 8, 0x43DF9798: 8}


def windows(version, tag, n, stock):
    row_table = struct.unpack_from('<Q', stock, SETUP_EVPTR + 8 * 43)[0] - BASE
    w = {
        'public version': (0xEB29FC, 12),
        'runtime identity': (0x14EAA90, 8),
        'trailer identity': (n - 11, 8),
        'EG CRC16': (n - 2, 2),
        'copy routine entry (gate hook)': (COPY_API_OFF, 4),
        'dispatcher menu-bank call (link hook)': (MENU_SITE - BASE, 4),
        'dispatcher custom-bank call (link hook)': (CUSTOM_SITE - BASE, 4),
        'change-notice routine entry (second notice for linked switches)': (POST_COMMIT - BASE, 4),
        'Bracketing burst handler entry': (BKT_HANDLER - BASE, 4),
        'text loader boundary': (0x1024D8C, 8),
        'shared language directory': (0x311C5A0, 36 * 8),
        'shared strings text': (0x770000, 0x10000),
        'shared string tables': (0x780000, 0x70000),
        'new code, sub-page, state material': (0x8A0000, 0x3000),
        'focus shift cursor table address (low half)': (0x405EF4D0 - BASE, 4),
        'focus shift cursor table address (high half)': (0x405EF4D8 - BASE, 4),
        'focus shift cursor table count': (0x405EF4EC - BASE, 4),
        'focus step width slider: arrow update entry': (SL_ARROWS - BASE, 4),
        **{f'focus step width slider layout {a:#x}': (a - BASE, n) for a, n in SL_LAYOUT_EDITS.items()},
        'Setup menu row 43': (SETUP_ROWS + 44 * 43, 44),
        'reused Setup row transition table (59 events)': (row_table, 59 * 32),
        'Setup menu refresh callback': (SETUP_CALLBACKS + 32, 8),
        'Setup menu hide site': (0x40597D8C - BASE, 4),
        'stub state callbacks': (pm.STATE_TABLE + pm.STATE_SIZE * pm.STATE_NEW + 0x28, 8),
        'stub state page record': (pm.STATE_TABLE + pm.STATE_SIZE * pm.STATE_NEW + 0x50, 8),
        'focus shift page entry: show row 5': (FS_HIDE_SITES[0] - BASE, 4),
        'focus shift per-frame remaining-shots load': (FS_FRAME_SITE - BASE, 4),
        'focus shift start: No. of shots read': (FS_START_SITE - BASE, 4),
        'standby: mode 0xC request call': (0x40FADB58 - BASE, 4),
        'focus shift page rows (two shown, reordered)': (FS_ROWS, 44 * 11),
        'focus shift page transition pointers (reordered)': (FS_EVPTR, 8 * 11),
        'focus shift page entry: show row 6': (FS_HIDE_SITES[1] - BASE, 4),
        'state 0xB5 callbacks pointer': (pm.STATE_TABLE + pm.STATE_SIZE * 0xB5 + 0x28, 8),
        'state 0xB5 page record pointer': (pm.STATE_TABLE + pm.STATE_SIZE * 0xB5 + 0x50, 8),
        'focus shift page refresh callback': (FS_CALLBACKS + 32, 8),
        'i-menu handler: focus shift case': (IM_SITE - BASE, 4),
        'menu app event 0xA case (i-menu start hook)': (MENU_EV_ENTRY - BASE, 8),
        'custom frame menu records': (CF_AREA[0], CF_AREA[1] - CF_AREA[0]),
        'grid routine: grid value test': (GRID_SITE - BASE, 4),
        **{f'interval timer edit {a:#x}': (a - BASE, 4) for a in IV_WORDS},
        **{f'interval timer hook {a:#x}': (a - BASE, 4) for a in IV_HOOKS},
        'state 0x1C4 page record pointer': (PICK_PAGE_PTR, 8),
        'photo grid picker entry callback': (PICK_CALLBACKS, 8),
        **{f'grid picker table load {a:#x}': (a - BASE, 4) for a in PICK_LOADS},
        'state 0xB6 callbacks pointer': (pm.STATE_TABLE + pm.STATE_SIZE * 0xB6 + 0x28, 8),
        'state 0xB6 page record pointer': (pm.STATE_TABLE + pm.STATE_SIZE * 0xB6 + 0x50, 8),
        'daily folder card-mount exit': (DF_MOUNT_SITE - BASE, 4),
        'daily folder card-mount path B': (DF_MOUNT_B - BASE, 4),
        'daily folder card-mount path C': (DF_MOUNT_C - BASE, 4),
        'daily folder clock-set call': (DF_CLOCK_SITE - BASE, 4),
        'state 0x1E page record pointer': (DF_PAGE_PTR, 8),
        'Storage folder refresh callback': (DF_CALLBACK, 8),
        'Auto ISO dial code': (AI_AREA[0], AI_AREA[1] - AI_AREA[0]),
        'ISO dial routine entry': (IP_DIAL - BASE, 4),
        'shutter display index clamp': (OV_STATE_SITE - BASE, 4),
        'shutter display colour': (OV_COLOR_SITE - BASE, 4),
        'ISO display key clamp': (OV_ISO_SITE - BASE, 4),
        'bank copy loop: item copy call (h9)': (BC_COPY_SITE - BASE, 4),
        'storage settings-notice handler entry (h9)': (BC_NOTICE_SITE - BASE, 4),
        'shooting-screen tick entry (i1)': (BC_TICK_SITE - BASE, 4),
    }
    for k in range(64):
        e, a = struct.unpack_from('<2Q', stock, FS_MENU_TABLE - BASE + 32 * k)
        if e == 0x3BB:
            break
        if a == FS_OPEN:
            w[f'photo shooting menu focus shift row: event {e:#x} action'] = (FS_MENU_TABLE - BASE + 32 * k + 8, 8)
    return w


def diff_ranges(a, b):
    """Exact runs of differing bytes (a run never spans an unchanged byte)."""
    out, i, n = [], 0, len(a)
    while i < n:
        if a[i] != b[i]:
            j = i + 1
            while j < n and a[j] != b[j]:
                j += 1
            out.append((i, j))
            i = j
        else:
            i += 1
    return out


def covering(allowed, a, b):
    """Names of the windows that together cover every byte of a..b, or [] when some byte is uncovered."""
    names, at = [], a
    spans = sorted((s, s + ln, name) for name, (s, ln) in allowed.items())
    while at < b:
        hit = [(e, name) for s, e, name in spans if s <= at < e]
        if not hit:
            return []
        end, name = max(hit)
        names.append(name)
        at = end
    return names


def disasm(raw, va):
    with tempfile.TemporaryDirectory() as d:
        r, o = Path(d) / 'c.bin', Path(d) / 'c.o'
        r.write_bytes(raw)
        subprocess.run(['llvm-objcopy', '-I', 'binary', '-O', 'elf64-littleaarch64',
                        '--rename-section', '.data=.text,code,alloc,load,readonly', str(r), str(o)], check=True)
        out = subprocess.run(['llvm-objdump', '-d', '--triple=aarch64', f'--adjust-vma={va:#x}', str(o)],
                             capture_output=True, text=True, check=True).stdout
    rows = []
    for ln in out.splitlines():
        m = re.match(r'^\s*([0-9a-f]+):\s+([0-9a-f]{8})\s+(\S+)\s*(.*)$', ln)
        if m:
            rows.append((int(m.group(1), 16), m.group(3), re.sub(r'\s*<.*$|\s*//.*$', '', m.group(4)).strip()))
    return rows


LOSSLESS_HE_WORDS = {0x409F0D04: (0x121E794A, 0x521F014A), 0x409F0DD4: (0x121E7908, 0x521F0108),
                     0x409F0E94: (0x121E7929, 0x521F0129), 0x409F1738: (0x121E7A10, 0x521F0210)}


STOP_BUDGET_US, STOP_BUDGET_WORDS = 1500000, (0x409F08CC, 0x409F08D4, 0x409F08DC)


def precapture_windows(eg0, eg1, lossless_he=False, budget_us=STOP_BUDGET_US):
    """--precapture: the toolkit v0.4.0 pre-capture edits (resources/precapture-v0.4.0.json, from the v0.4.0 toolkit's
    combinations.json): each window must hold exactly the reviewed bytes (old and new SHA-256)."""
    recipe = json.loads((Path(__file__).resolve().parent / 'resources/precapture-v0.4.0.json').read_text())
    out = {}
    for row in recipe['edits']:
        at, n = int(row['offset'], 16), row['bytes']
        got = bytearray(eg1[at:at + n])
        if lossless_he and row['purpose'] == 'pre-capture code':
            # exactly the four "HE* or lossless" tests changed to "HE* only"; everything else the reviewed code
            for va_, (old, new) in LOSSLESS_HE_WORDS.items():
                o = va_ - BASE - at
                require(0 <= o < n and struct.unpack_from('<I', got, o)[0] == new, f'lossless-HE word {va_:#x}')
                struct.pack_into('<I', got, o, old)
        if row['purpose'] == 'pre-capture code':
            # the stop budget: three `mov w8, #byte` of set32(q+0x68, DEFAULT_BUDGET), byte 3 stays `strb wzr`
            require(0 < budget_us < 1 << 24, 'stop budget')
            for k, va_ in enumerate(STOP_BUDGET_WORDS):
                o = va_ - BASE - at
                require(struct.unpack_from('<I', got, o)[0] == 0x52800008 | (((budget_us >> 8 * k) & 0xFF) << 5),
                        f'stop budget word {va_:#x}')
                struct.pack_into('<I', got, o, 0x52800008 | (((STOP_BUDGET_US >> 8 * k) & 0xFF) << 5))
        require(sha(eg0[at:at + n]) == row['old_sha256'] and sha(bytes(got)) == row['new_sha256'],
                f'pre-capture window {at:#x} differs from the reviewed recipe')
        out[f'pre-capture {at:#x}'] = (at, n)
    return out


def pixelshift_windows(eg0, eg1):
    """--pixelshift: the toolkit v0.4.0 pixel-shift edits (resources/pixelshift-v0.4.0.json): each window must hold
    exactly the reviewed bytes (old and new SHA-256); its strings are checked with the shared string tables."""
    recipe = json.loads((Path(__file__).resolve().parent / 'resources/pixelshift-v0.4.0.json').read_text())
    out = {}
    for row in recipe['edits']:
        at, n = int(row['offset'], 16), row['bytes']
        require(sha(eg0[at:at + n]) == row['old_sha256'] and sha(eg1[at:at + n]) == row['new_sha256'],
                f'pixel-shift window {at:#x} differs from the reviewed recipe')
        out[f'pixel-shift {at:#x}'] = (at, n)
    return out


def verify(stock_raw, out_raw, version, tag, precapture=False, pixelshift=False, lossless_he=False, budget_us=STOP_BUDGET_US):
    require_official_input(stock_raw)
    ref, new = Package(stock_raw), Package(out_raw)
    require(len(new.eg) == len(ref.eg) and binascii.crc_hqx(new.eg, 0) == 0, 'EG length or CRC')
    for i in (0, 1, 3, 4):
        require(new.modules[i] == ref.modules[i], f'module {i} changed')
    require(new.modules[2]['name'] == f'eg2070_{version.replace(".", "")}{tag}.bi', 'EG module name')
    eg0, eg1 = ref.eg, new.eg
    ident = f'{version}.{tag}'.encode()
    require(eg1[0x14EAA90:0x14EAA98] == ident and eg1[len(eg1) - 11:len(eg1) - 3] == ident, 'identity text')
    allowed = windows(version, tag, len(eg1), eg0)
    pc = precapture_windows(eg0, eg1, lossless_he, budget_us) if precapture else {}
    pc.update(pixelshift_windows(eg0, eg1) if pixelshift else {})
    require(not any(a < s + n and s < a + m for a, m in pc.values() for s, n in allowed.values()),
            'pre-capture window overlaps a menu-bank window')
    allowed.update(pc)
    ranges = diff_ranges(eg0, eg1)
    report = []
    for a, b in ranges:
        owners = covering(allowed, a, b)
        require(owners, f'unexpected change {a:#x}..{b:#x}')
        report.append(dict(start=a, end=b, window=owners[0], windows=owners))
    # code region: only these windows may differ
    code_ok = {'public version', 'runtime identity', 'copy routine entry (gate hook)', 'text loader boundary',
               'dispatcher menu-bank call (link hook)', 'dispatcher custom-bank call (link hook)',
               'change-notice routine entry (second notice for linked switches)', 'Bracketing burst handler entry',
               'Setup menu hide site', 'new code, sub-page, state material', 'shared strings text',
               'shared string tables', 'focus shift page entry: show row 5', 'focus shift page entry: show row 6',
               'focus shift per-frame remaining-shots load', 'focus shift start: No. of shots read', 'standby: mode 0xC request call',
               'focus shift cursor table address (low half)', 'focus shift cursor table address (high half)',
               'focus shift cursor table count', 'focus step width slider: arrow update entry',
               'i-menu handler: focus shift case', 'custom frame menu records', 'grid routine: grid value test'} | \
              {f'grid picker table load {a:#x}' for a in PICK_LOADS} | \
              {f'interval timer edit {a:#x}' for a in IV_WORDS} | {f'interval timer hook {a:#x}' for a in IV_HOOKS} | \
              {'daily folder card-mount exit', 'daily folder card-mount path B', 'daily folder card-mount path C',
               'daily folder clock-set call'} | \
              {'Auto ISO dial code', 'ISO dial routine entry', 'shutter display index clamp', 'shutter display colour',
               'ISO display key clamp'} | \
              {'bank copy loop: item copy call (h9)', 'storage settings-notice handler entry (h9)',
               'shooting-screen tick entry (i1)'} | set(pc)
    for r in report:
        if r['start'] < CODE_REGION_END and not set(r['windows']) <= code_ok:
            raise ValueError(f'unexpected code-region change: {r}')
    # the hook
    word = struct.unpack_from('<I', eg1, COPY_API_OFF)[0]
    require(word >> 26 == 0b000101, 'hook is not an unconditional branch')
    delta = word & 0x3FFFFFF
    delta = delta - (1 << 26) if delta & (1 << 25) else delta
    gate = 0x41013A14 + (delta << 2)
    require(0x40A00000 <= gate < 0x40A00FF0, 'gate outside the new code page')
    code_all = eg1[0x8A0000:0x8A0000 + 0x1000]
    rows_all = disasm(code_all, BASE + 0x8A0000)
    by_addr = {a: (m, o) for a, m, o in rows_all}
    require(by_addr[gate][0] == 'cbnz', 'gate does not start with the source-slot test')
    native = [a for a, (m, o) in by_addr.items() if struct.unpack_from('<I', eg1, a - BASE)[0] == 0xF81E0FF4 and
              a + 4 in by_addr and by_addr[a + 4][0] == 'b' and int(by_addr[a + 4][1], 16) == 0x41013A18]
    require(len(native) == 1, 'expected exactly one displaced-instruction copy')
    nb = by_addr[native[0] + 4]
    require(nb[0] == 'b' and int(nb[1], 16) == 0x41013A18, 'native entry must continue at the copy routine body')
    # code extent: everything before the value texts (AUTO, KEEP, A+LINK, K+LINK, SAVED, FAILED in 16-byte slots)
    texts = code_all.find(b'AUTO' + b'\0' * 12 + b'KEEP' + b'\0' * 12)
    require(texts > 0 and texts % 4 == 0, 'value texts not found in the new code page')
    limit = BASE + 0x8A0000 + texts
    allowed_stock = {0x41012C84, 0x403AE0F8, 0x403B0048, 0x403B00B8, 0x40597E6C, 0x4050A6F0, 0x403F2920,
                     0x403F645C, 0x41013A18, CUSTOM_THUNK, TXN_SET, S_MENU, S_CUSTOM, SET_ITEM, DISPATCHER, POST_COMMIT + 4,
                     BKT_HANDLER + 4} | FS_STOCK_CALLS
    for a, m, o in rows_all:
        if a >= limit:
            break
        if m in ('b', 'bl') or m.startswith('b.') or m in ('cbz', 'cbnz', 'tbz', 'tbnz'):
            tgt = int(o.split()[-1], 16)
            inside = BASE + 0x8A0000 <= tgt < limit
            require(inside or tgt in allowed_stock, f'branch at {a:#x} to unexpected {tgt:#x}')
    texts_end = texts + (N_TEXTS + len(FS_TEXTS)) * TEXT_SLOT
    require(code_all[texts:texts_end] == b''.join(t.ljust(TEXT_SLOT, b'\0') for t in
                                                (b'AUTO', b'KEEP', b'A+LINK', b'K+LINK', b'SAVED', b'FAILED') + FS_TEXTS),
            'value texts differ')
    require(not any(code_all[texts_end:]), 'unexpected data after the value texts')
    calls = [(a, o) for a, m, o in rows_all if a < limit and m == 'bl' and int(o.split()[-1], 16) == native[0]]
    require(len(calls) == 4, 'the save command does not call the copy routine as expected')
    code_rows = [r for r in rows_all if r[0] < limit]
    addrs = [a for a, _, _ in code_rows]

    def const_before(k):
        """The 32-bit constant built in w0 by the mov/movk pair that precedes row k (searching back a few rows)."""
        for j in range(k - 1, max(k - 6, 0), -1):
            a, m, o = code_rows[j]
            if m == 'movk' and o.startswith('w0,'):
                hi = int(o.split('#')[1].split(',')[0], 16)
                lo = int(code_rows[j - 1][2].split('#')[1], 16)
                require(code_rows[j - 1][1] == 'mov' and code_rows[j - 1][2].startswith('w0,'), 'constant load shape')
                return hi << 16 | lo
        raise ValueError('no constant before the call')
    # per-bank release mode: the stock dispatcher is called exactly twice, for the two release-mode items, and the two
    # stock handler calls for those items are where the notes say they are
    disp = [k for k, (a, m, o) in enumerate(code_rows) if m == 'bl' and int(o.split()[-1], 16) == DISPATCHER]
    require(len(disp) == 2 and [const_before(k) for k in disp] == [REL_MODE, REL_SUB],
            'release mode: dispatcher calls differ')
    require(struct.unpack_from('<I', eg0, 0x410EB6F0 - BASE)[0] == 0x97FFFACD and
            struct.unpack_from('<I', eg0, 0x410EB70C - BASE)[0] == 0x97FFFAC9, 'stock release-mode handler calls differ')
    require(struct.unpack_from('<5Q', eg0, 0x4C59188) == tuple(0xA03D5C0DC + 0x2D0 * k for k in range(5)),
            'stock slot addresses of the carrier item differ')
    for i in (REL_MODE, REL_SUB):                      # stock bank lists never carry them
        for lst, n in ((0xA0299E888, 465), (0xA0299EFCC, 11), (0xA0299EFF8, 609)):
            ids = struct.unpack_from(f'<{n}I', eg0, lst - 0xA02808000 + 0x4B13000)
            require(all((x & 0xFFFFFF) != (i & 0xFFFFFF) for x in ids), f'{i:#x} is in a stock bank list')
    # menu_switch: the only call of the stock menu-bank switch from the new code; its thunk has the stock shape
    smenu = [a for a, m, o in code_rows if m == 'bl' and int(o.split()[-1], 16) == S_MENU]
    require(len(smenu) == 1, 'expected exactly one call of the stock menu-bank switch')
    thunk_at = [a for a in addrs if struct.unpack_from('<3I', eg1, a - BASE) == (0x2A0103E8, 0x320003E1, 0x2A0803E0)]
    require(len(thunk_at) == 1, 'menu thunk not found')
    menu_thunk, menu_switch = thunk_at[0], thunk_at[0] + 12
    require(by_addr[menu_switch][0] == 'stp' and menu_switch < smenu[0] < menu_switch + 0x80, 'menu_switch shape')
    # change notice: the stock entry branches to a wrapper that calls the displaced-entry copy at most twice
    word = struct.unpack_from('<I', eg1, POST_COMMIT - BASE)[0]
    require(word >> 26 == 0b000101, 'change-notice hook is not an unconditional branch')
    d = word & 0x3FFFFFF
    post_wrap = POST_COMMIT + ((d - (1 << 26) if d & (1 << 25) else d) << 2)
    require(BASE + 0x8A0000 <= post_wrap < limit and by_addr[post_wrap][0] == 'stp', 'change-notice wrapper outside the new code')
    pn = [a for a in addrs if struct.unpack_from('<I', eg1, a - BASE)[0] == 0xA9BD5BF7]
    require(len(pn) == 1 and by_addr[pn[0] + 4][0] == 'b' and int(by_addr[pn[0] + 4][1], 16) == POST_COMMIT + 4,
            'displaced change-notice entry differs')
    require(sum(1 for a, m, o in code_rows if m == 'bl' and int(o.split()[-1], 16) == pn[0]) == 2,
            'change-notice wrapper: expected two calls of the stock routine')
    require(struct.unpack_from('<I', eg0, POST_COMMIT - BASE)[0] == 0xA9BD5BF7, 'stock change-notice entry differs')
    # bracketing burst: the stock handler entry branches to a wrapper that calls the displaced-entry copy exactly once
    word = struct.unpack_from('<I', eg1, BKT_HANDLER - BASE)[0]
    require(word >> 26 == 0b000101, 'bracketing-burst hook is not an unconditional branch')
    d = word & 0x3FFFFFF
    bkt_wrap = BKT_HANDLER + ((d - (1 << 26) if d & (1 << 25) else d) << 2)
    require(BASE + 0x8A0000 <= bkt_wrap < limit and by_addr[bkt_wrap][0] == 'stp', 'bracketing-burst wrapper outside the new code')
    bn = [a for a in addrs if struct.unpack_from('<I', eg1, a - BASE)[0] == 0xF81D0FF6]
    require(len(bn) == 1 and by_addr[bn[0] + 4][0] == 'b' and int(by_addr[bn[0] + 4][1], 16) == BKT_HANDLER + 4,
            'displaced bracketing-burst entry differs')
    require(sum(1 for a, m, o in code_rows if m == 'bl' and int(o.split()[-1], 16) == bn[0]) == 1,
            'bracketing-burst wrapper: expected one call of the stock handler')
    require(struct.unpack_from('<I', eg0, BKT_HANDLER - BASE)[0] == 0xF81D0FF6, 'stock bracketing-burst entry differs')
    # focus shift end point: the two stock sites are `bl`s into the new code, the hide calls now show, refresh wrapped
    def bl_into(site, stock_word, name):
        require(struct.unpack_from('<I', eg0, site - BASE)[0] == stock_word, f'stock {name} differs')
        w = struct.unpack_from('<I', eg1, site - BASE)[0]
        require(w >> 26 == 0b100101, f'{name} is not a bl')
        d = w & 0x3FFFFFF
        tgt = site + ((d - (1 << 26) if d & (1 << 25) else d) << 2)
        require(BASE + 0x8A0000 <= tgt < limit, f'{name}: target outside the new code')
        return tgt
    remain = bl_into(FS_FRAME_SITE, 0xB9400108, 'focus shift remaining-shots load')
    shots = bl_into(FS_START_SITE, 0x94017C48, 'focus shift No. of shots read')
    i = addrs.index(remain)
    body = code_rows[i:i + 64]
    end = next(k for k, (a, m, o) in enumerate(body) if m == 'ret')
    body = body[:end + 1]
    saves = [o for a, m, o in body[:8] if m == 'stp']
    loads = [o for a, m, o in body if m == 'ldp' and o.startswith('x')]
    require(body[0][1:] == ('sub', 'sp, sp, #0x70') and body[-2][1:] == ('add', 'sp, sp, #0x70'), 'fs_remain frame')
    for pair in ('x0, x1', 'x2, x3', 'x4, x5', 'x6, x7', 'x19, x20', 'x21, x22'):
        require(any(o.startswith(pair) for o in saves) and any(o.startswith(pair) for o in loads),
                f'fs_remain does not preserve {pair}')
    require(body[-10][1:] == ('mov', 'w8, w20'), 'fs_remain must return the count in w8')
    first = code_rows[addrs.index(shots) + 1]
    require(first[1] == 'bl' and int(first[2].split()[-1], 16) == 0x41012C84, 'fs_shots must start with the stock read')
    for site in FS_HIDE_SITES:
        require(struct.unpack_from('<I', eg0, site - BASE)[0] == 0x320003E2 and
                struct.unpack_from('<I', eg1, site - BASE)[0] == 0x2A1F03E2, f'focus shift row show site {site:#x}')
    # c7 rows: stock rows 0..10 in the order FS_ORDER; the two formerly hidden rows are the end point row (value + arrow,
    # item 0x2C86) and the current focus row (value, item 0x2C4F); every other row and its transition pointer is stock
    rows0 = [struct.unpack_from('<11I', eg0, FS_ROWS + 44 * k) for k in range(11)]
    ptr0 = [struct.unpack_from('<Q', eg0, FS_EVPTR + 8 * k)[0] for k in range(11)]
    rows1 = [struct.unpack_from('<11I', eg1, FS_ROWS + 44 * k) for k in range(11)]
    ptr1 = [struct.unpack_from('<Q', eg1, FS_EVPTR + 8 * k)[0] for k in range(11)]
    require([r[6] for r in rows1] == [rows0[k][6] for k in FS_ORDER], 'focus shift rows: order by item')
    tables = {}
    for k, src in enumerate(FS_ORDER):
        if src in (5, 6):
            r = rows1[k]
            require(r[1:4] == (0xFFFF, 0xFFFF, 0) and r[4] == (0x101049 if src == 5 else 0x101009) and r[5] == 0xFFFF and
                    r[7:] == rows0[1][7:], f'focus shift row {src} record')
            tables[src] = ptr1[k]
        else:
            require(rows1[k] == rows0[src] and ptr1[k] == ptr0[src], f'focus shift row {src} not stock')
    src_t = ptr0[7] - BASE                                       # stock "Focus position auto reset" table
    for row, target in ((5, 0xB5), (6, 0x68C)):
        t = tables[row] - BASE
        require(0x8A1000 <= t < 0x8A3000, f'focus shift row {row}: transition table outside the new material')
        oks, j = [], 0
        while True:
            e, act, g, tg = struct.unpack_from('<4Q', eg1, t + 32 * j)
            e0, a0, g0, t0 = struct.unpack_from('<4Q', eg0, src_t + 32 * j)
            if a0 == 0x4051226C:
                require((e, act, g, tg) == (e0, 0, g0, target), f'focus shift row {row}: OK transition {e0:#x}')
                oks.append(e)
            else:
                require((e, act, g, tg) == (e0, a0, g0, t0), f'focus shift row {row}: transition {e0:#x} changed')
            j += 1
            if e0 == 0x3BB:
                break
        require(oks == [0x286, 0x28B, 0x2AE], f'focus shift row {row}: OK events')
    require(struct.unpack_from('<Q', eg0, FS_CALLBACKS + 32)[0] == 0x405EF210, 'stock focus shift refresh callback')
    page_refresh = struct.unpack_from('<Q', eg1, FS_CALLBACKS + 32)[0]
    # state 0xB5: the end point sub-page (entry and OK in the new code, page in the new material)
    cb = struct.unpack_from('<Q', eg1, pm.STATE_TABLE + pm.STATE_SIZE * 0xB5 + 0x28)[0]
    page = struct.unpack_from('<Q', eg1, pm.STATE_TABLE + pm.STATE_SIZE * 0xB5 + 0x50)[0]
    require(BASE + 0x8A1000 <= cb < BASE + 0x8A3000 and BASE + 0x8A1000 <= page < BASE + 0x8A3000, 'state 0xB5 material outside the new material')
    entry = struct.unpack_from('<Q', eg1, cb - BASE)[0]
    require(BASE + 0x8A0000 <= entry < limit and by_addr[entry][0] == 'stp', 'end point sub-page entry')
    require(struct.unpack_from('<4Q', eg1, cb - BASE + 8) == tuple(pm.NRAW_CALLBACKS[1:]), 'end point sub-page: stock option-page callbacks')
    # the page is the focus shift page's own record and layout with two new rows (title and guide string changed)
    fs_page = 0xA028CF400 - 0xA02808000 + 0x4B13000
    stock_page, new_page = eg0[fs_page:fs_page + 0x50], eg1[page - BASE:page - BASE + 0x50]
    require(new_page[:8] == stock_page[:8] and new_page[0x22:] == stock_page[0x22:] and
            new_page[0x20:0x22] == struct.pack('<H', 2), 'end point sub-page record')
    lay, rows_at, evp = struct.unpack_from('<3Q', new_page, 8)
    stock_lay = eg0[0x43DF8D58 - BASE:0x43DF8EF0 - BASE]
    new_lay = eg1[lay - BASE:lay - BASE + len(stock_lay)]
    require(new_lay[:0x44] == stock_lay[:0x44] and new_lay[0x48:0xCC] == stock_lay[0x48:0xCC] and
            new_lay[0xD0:] == stock_lay[0xD0:] and struct.unpack_from('<I', stock_lay, 0x44)[0] == 0x561 and
            struct.unpack_from('<I', stock_lay, 0xCC)[0] == 0xA4C,
            'end point sub-page layout (only the title and the "Interrupt after start" guide string change)')
    for row in range(2):
        r = struct.unpack_from('<11I', eg1, rows_at - BASE + 44 * row)
        require(r[1:4] == (0xFFFF, 0xFFFF, 0) and r[4] == 0x101000 and r[5] == 0xFFFF and r[6] == 0x35BA + row and
                r[7:] == rows0[1][7:], f'end point sub-page row {row}')
    # the second code block (GUI area): from the sub-page's OK action up to its 2^x table
    ok_j = [j for j in range(14) if struct.unpack_from('<4Q', eg0, pm.NRAW_EVENTS + 32 * j)[1] == pm.NRAW_OK][0]
    ok_action = struct.unpack_from('<4Q', eg1, struct.unpack_from('<Q', eg1, evp - BASE)[0] - BASE + 32 * ok_j)[1]
    exp = b''.join(struct.pack('<I', round(65536 * 2 ** (i / 32))) for i in range(33))
    lens_lo = ok_action
    lens_hi = BASE + eg1.find(exp, lens_lo - BASE)
    require(BASE + 0x8A1000 <= lens_lo < lens_hi < BASE + FS_GUI_END and (lens_hi - lens_lo) % 4 == 0,
            'second code block outside the GUI area')
    lens_rows = disasm(eg1[lens_lo - BASE:lens_hi - BASE], lens_lo)
    lens_by = {a: (m, o) for a, m, o in lens_rows}
    require(lens_by[lens_lo][0] == 'stp' and page_refresh in lens_by and lens_by[page_refresh][0] == 'stp',
            'second code block: OK action / page refresh entries')
    # the page refresh wrapper's first call is the main block's wrapper, whose first call is the stock refresh
    pr = [r for r in lens_rows if r[0] >= page_refresh]
    first = int(next(o for a, m, o in pr if m == 'bl').split()[-1], 16)
    require(first in by_addr and by_addr[first][0] == 'stp', 'page refresh: first call is not the main wrapper')
    calls = [int(o.split()[-1], 16) for a, m, o in code_rows[addrs.index(first):addrs.index(first) + 6] if m == 'bl']
    require(calls == [0x405EF210], 'focus shift refresh wrapper must call the stock refresh first')
    main_ok = set(addrs)
    lens_calls = set()
    for a, m, o in lens_rows:
        if m in ('b', 'bl') or m.startswith('b.') or m in ('cbz', 'cbnz', 'tbz', 'tbnz'):
            tgt = int(o.split()[-1], 16)
            if not lens_lo <= tgt < lens_hi:
                require(tgt in main_ok or tgt in LENS_STOCK_CALLS or tgt in (FS_START, FS_BUSY, FS_OPEN, IM_RESUME, MENU_TOP, MENU_EV_STOCK),
                        f'second code block: branch at {a:#x} to {tgt:#x}')
                lens_calls.add(tgt)
    require(LENS_STOCK_CALLS | {FS_START, FS_BUSY, FS_OPEN, IM_RESUME, MENU_TOP, MENU_EV_STOCK} <= lens_calls, 'second code block: expected stock calls missing')
    # its only stores outside the stack: the end point distance halfword and (c8) the i-menu start byte, both in the
    # zero gap (RW alias): strh distance; strb w10 (armed), strb wzr (disarmed by the menu row), strb wzr (consumed)
    stores = [(a, m, o) for a, m, o in lens_rows if m.startswith('st') and 'sp' not in o]
    require([(m, o.split(',')[0]) for a, m, o in stores] == [('strh', 'w19'), ('strb', 'w10'), ('strb', 'wzr'), ('strb', 'wzr')] and
            all(o.endswith('[x9]') for a, m, o in stores), 'second code block: unexpected store')
    require(not any(eg1[0x8A2F00:0x8A2F10]) and not any(eg0[0x8A2F00:0x8A2F10]), 'distance halfword is not in the zero gap')
    consts, cur = [], None
    for a, m, o in lens_rows:
        if m == 'mov' and o.startswith('x9, #'):
            cur = int(o.split('#')[1], 16)
        elif m == 'movk' and o.startswith('x9, #') and cur is not None:
            parts = o.split('#')
            cur |= int(parts[1].split(',')[0], 16) << int(parts[2])
            if '#48' in o:
                consts.append(cur)
                cur = None
    require(consts == [0xA10002F00] * 2 + [FS_ARM] * 3 and 0xA10002F00 == BASE + 0x8A2F00 + 0xA0F800000 - 0x40200000,
            f'second code block: distance address {[hex(c) for c in consts]}')
    # c8: the i-menu handler's focus shift case branches to the arm routine: busy test, store 1, w0 = 0xB1, back
    require(struct.unpack_from('<I', eg0, IM_SITE - BASE)[0] == IM_SITE_STOCK, 'stock i-menu focus shift case')
    w = struct.unpack_from('<I', eg1, IM_SITE - BASE)[0]
    require(w >> 26 == 0b000101, 'i-menu focus shift case is not a branch')
    d = w & 0x3FFFFFF
    arm = IM_SITE + ((d - (1 << 26) if d & (1 << 25) else d) << 2)
    arm_rows = [r for r in lens_rows if arm <= r[0] < arm + 11 * 4]
    require(lens_lo <= arm < lens_hi and [m for a, m, o in arm_rows] ==
            ['bl', 'tbz', 'b', 'mov', 'movk', 'movk', 'movk', 'mov', 'strb', 'mov', 'b'] and
            int(arm_rows[0][2].split()[-1], 16) == FS_BUSY and arm_rows[9][2] == 'w0, #0xb1' and
            int(arm_rows[10][2].split()[-1], 16) == IM_RESUME and arm_rows[7][2] == 'w10, #0x1', 'i-menu arm routine')
    # the photo shooting menu row's open events: disarm (store zero), then the stock open action
    opens = []
    for k in range(64):
        e, a0 = struct.unpack_from('<2Q', eg0, FS_MENU_TABLE - BASE + 32 * k)
        a1 = struct.unpack_from('<Q', eg1, FS_MENU_TABLE - BASE + 32 * k + 8)[0]
        if e == 0x3BB:
            break
        if a0 == FS_OPEN:
            opens.append((e, a1))
        else:
            require(a1 == a0, 'photo shooting menu focus shift row: other transition changed')
    require([e for e, _ in opens] == [0x286, 0x28B, 0x29F, 0x2AE] and len({a for _, a in opens}) == 1, 'photo shooting menu open events')
    disarm = opens[0][1]
    dis_rows = [r for r in lens_rows if disarm <= r[0] < disarm + 6 * 4]
    require(lens_lo <= disarm < lens_hi and [m for a, m, o in dis_rows] == ['mov', 'movk', 'movk', 'movk', 'strb', 'b'] and
            dis_rows[4][2] == 'wzr, [x9]' and int(dis_rows[5][2].split()[-1], 16) == FS_OPEN, 'photo shooting menu disarm wrapper')
    # the menu's event-0xA case: consume the byte; Start only on the focus shift page; always the stock case after
    require(struct.unpack_from('<Q', eg0, MENU_EV_ENTRY - BASE)[0] == MENU_EV_STOCK, 'stock menu event 0xA case')
    tick = struct.unpack_from('<Q', eg1, MENU_EV_ENTRY - BASE)[0]
    tick_rows = [r for r in lens_rows if tick <= r[0] < tick + 15 * 4]
    tgt = lambda r: int(r[2].split()[-1], 16)
    tick_rows = tick_rows[:14]
    require(lens_lo <= tick < lens_hi and [m for a, m, o in tick_rows] ==
            ['mov', 'movk', 'movk', 'movk', 'ldrb', 'cbz', 'strb', 'bl', 'cbz', 'ldrh', 'cmp', 'b.ne', 'bl', 'b'],
            'menu event 0xA hook shape')
    require(tgt(tick_rows[7]) == MENU_TOP and tick_rows[10][2] == 'w8, #0xb1' and tgt(tick_rows[12]) == FS_START and
            tgt(tick_rows[13]) == MENU_EV_STOCK and tgt(tick_rows[5]) == tick_rows[13][0] and tgt(tick_rows[8]) == tick_rows[13][0] and
            tgt(tick_rows[11]) == tick_rows[13][0] and tick_rows[6][2] == 'wzr, [x9]', 'menu event 0xA hook')
    starts = [r for r in lens_rows if r[1] == 'bl' and tgt(r) == FS_START]
    require(len(starts) == 1, 'second code block: Start called once')
    for row in range(2):
        tbl = struct.unpack_from('<Q', eg1, evp - BASE + 8 * row)[0]
        for j in range(14):
            e, a, g, tg = struct.unpack_from('<4Q', eg1, tbl - BASE + 32 * j)
            e0, a0, g0, t0 = struct.unpack_from('<4Q', eg0, pm.NRAW_EVENTS + 32 * j)
            if a0 == pm.NRAW_OK:
                require(a == ok_action and (e, g, tg) == (e0, g0, 0x68D), f'end point sub-page row {row}: OK -> our action, back')
            else:
                require((e, a, g, tg) == (e0, a0, g0, t0), f'end point sub-page row {row}: transition {e0:#x} changed')
    # standby: the only mode-0xC request calls a hook that forgets the end point and tail-calls the request
    wake = bl_into(0x40FADB58, 0x94003AC5, 'standby mode request')
    wbody = code_rows[addrs.index(wake):addrs.index(wake) + 8]
    require([m for a, m, o in wbody[:1]] == ['stp'] and any(m == 'b' and o.split()[-1] == '0x40fbc66c' for a, m, o in wbody) and
            sum(1 for a, m, o in wbody if m == 'bl') == 1, 'standby hook must store the end point once and tail-call 0x40FBC66C')
    # focus shift cursor table: the stock nine entries plus the end point row, loaded by the patched mov/movk/mov
    require(struct.unpack_from('<3I', eg0, 0x405EF4D0 - BASE)[::2] == (0xD293DA16, 0xF2A85656) and
            struct.unpack_from('<I', eg0, 0x405EF4EC - BASE)[0] == 0x52800121, 'stock focus shift cursor code')
    lo, hi = (struct.unpack_from('<I', eg1, a - BASE)[0] for a in (0x405EF4D0, 0x405EF4D8))
    require(lo & 0xFFE0001F == 0xD2800016 and hi & 0xFFE0001F == 0xF2A00016, 'focus shift cursor table load shape')
    nav = ((hi >> 5) & 0xFFFF) << 16 | ((lo >> 5) & 0xFFFF)
    require(BASE + 0x8A1000 <= nav < BASE + 0x8A3000, 'focus shift cursor table outside the new material')
    require(struct.unpack_from('<I', eg1, 0x405EF4EC - BASE)[0] == 0x52800141, 'focus shift cursor table count is not 10')
    stock_nav = eg0[0x42B29ED0 - BASE:0x42B29ED0 - BASE + 72]
    require(eg1[nav - BASE:nav - BASE + 80] == stock_nav + struct.pack('<IHH', 0x2C86, 0xFFFF, 1), 'focus shift cursor table content')
    # focus step width slider: entry branch to a wrapper that calls the displaced-entry copy once, then writes the line
    require(struct.unpack_from('<I', eg0, SL_ARROWS - BASE)[0] == 0xF81E0FF4, 'stock slider arrow routine entry')
    w = struct.unpack_from('<I', eg1, SL_ARROWS - BASE)[0]
    require(w >> 26 == 0b000101, 'slider hook is not an unconditional branch')
    d = w & 0x3FFFFFF
    sl_wrap = SL_ARROWS + ((d - (1 << 26) if d & (1 << 25) else d) << 2)
    require(BASE + 0x8A0000 <= sl_wrap < limit and by_addr[sl_wrap][0] == 'stp', 'slider wrapper outside the new code')
    sn = [a for a in addrs if struct.unpack_from('<I', eg1, a - BASE)[0] == 0xF81E0FF4 and
          by_addr[a + 4][0] == 'b' and int(by_addr[a + 4][1], 16) == SL_ARROWS + 4]
    require(len(sn) == 1, 'displaced slider arrow entry differs')
    body = code_rows[addrs.index(sl_wrap):addrs.index(sl_wrap) + 8]
    require([int(o.split()[-1], 16) for a, m, o in body if m == 'bl'][:1] == [sn[0]], 'slider wrapper must call the stock routine first')
    # link banks: the two dispatcher calls

    def bl_target(site):
        w = struct.unpack_from('<I', eg1, site - BASE)[0]
        require(w >> 26 == 0b100101, f'dispatcher call {site:#x} is not a bl')
        d = w & 0x3FFFFFF
        d = d - (1 << 26) if d & (1 << 25) else d
        return site + (d << 2)
    wrappers = {}
    for site, thunk, out_expected, in_expected, name in (
            (MENU_SITE, menu_thunk, {TXN_SET, S_CUSTOM, 0x41012C84}, {menu_thunk}, 'menu'),
            (CUSTOM_SITE, CUSTOM_THUNK, {CUSTOM_THUNK, TXN_SET, 0x41012C84}, {menu_switch}, 'custom')):
        hook = bl_target(site)
        require(BASE + 0x8A0000 <= hook < limit, f'{name} link wrapper outside the new code')
        i = addrs.index(hook)
        body = code_rows[i:]
        # the wrapper = everything up to and including its closing tail call `b <thunk>`
        end = next(k for k, (a, m, o) in enumerate(body) if m == 'b' and int(o.split()[-1], 16) == thunk)
        body = body[:end + 1]
        first = [m for _, m, _ in body[:6]]
        require(first[:4] == ['mov', 'movk', 'movk', 'movk'] and first[4] == 'ldrb' and first[5] == 'tbz',
                f'{name} wrapper does not start with the switch-bit test')
        tgt = {int(o.split()[-1], 16) for a, m, o in body if m == 'bl'}
        inside = {t for t in tgt if BASE + 0x8A0000 <= t < limit}
        outside = tgt - inside
        require(outside == out_expected, f'{name} wrapper calls {[hex(t) for t in sorted(outside)]}')
        helper = inside - in_expected
        require(inside >= in_expected and len(helper) == 1 and by_addr[next(iter(helper))][0] == 'ldr',
                f'{name} wrapper: unexpected inner call')
        require(sum(1 for a, m, o in body if m == 'ret') == 1, f'{name} wrapper: expected one ret')
        wrappers[name] = hex(hook)
    # ---- d0: custom frame -----------------------------------------------------------------------------------------
    # the code sits in the executable GUI area (hook target .. value formats); the menu records in CF_AREA
    require(struct.unpack_from('<I', eg0, GRID_SITE - BASE)[0] == 0x510006C8, 'stock grid value test')
    w = struct.unpack_from('<I', eg1, GRID_SITE - BASE)[0]
    require(w >> 26 == 0b000101, 'grid hook is not a branch')
    d = w & 0x3FFFFFF
    draw = GRID_SITE + ((d - (1 << 26) if d & (1 << 25) else d) << 2)
    require(BASE + 0x8A1000 <= draw < BASE + FS_GUI_END, 'custom frame code outside the GUI area')
    gui = eg1[draw - BASE:BASE + FS_GUI_END - BASE]
    fmt = gui.find(CF_TEXTS[0] + b'\0' * 8)
    require(fmt > 0 and fmt % 4 == 0 and
            gui[fmt:fmt + 64] == b''.join(t.ljust(16, b'\0') for t in CF_TEXTS), 'custom frame: value formats')
    # e0: the interval guard code follows the custom frame data (16-byte aligned); nothing after it
    iv_lo = (draw + fmt + 80 + 15) & ~15
    iv_targets = {}
    for site, (stock_w, backs) in IV_HOOKS.items():
        require(struct.unpack_from('<I', eg0, site - BASE)[0] == stock_w, f'stock interval hook site {site:#x}')
        w = struct.unpack_from('<I', eg1, site - BASE)[0]
        require(w >> 26 == 0b000101, f'interval hook {site:#x} is not a branch')
        d = w & 0x3FFFFFF
        iv_targets[site] = site + ((d - (1 << 26) if d & (1 << 25) else d) << 2)
    for site in DF_OLD_SITES:
        stock_call = 0x94000000 | (((F_ROOM - site) >> 2) & 0x3FFFFFF)
        require(struct.unpack_from('<I', eg0, site - BASE)[0] == stock_call and
                struct.unpack_from('<I', eg1, site - BASE)[0] == stock_call, f'release folder check {site:#x} must be stock')
    require(struct.unpack_from('<I', eg0, DF_FILE_SITE - BASE)[0] == DF_FILE_STOCK and
            struct.unpack_from('<I', eg1, DF_FILE_SITE - BASE)[0] == DF_FILE_STOCK, 'file-creation wrapper entry must be stock (h7)')
    df_entries = {}
    for site, stock in ((DF_MOUNT_SITE, DF_MOUNT_STOCK), (DF_MOUNT_B, DF_MOUNT_B_STOCK), (DF_MOUNT_C, DF_MOUNT_C_STOCK),
                        (DF_CLOCK_SITE, DF_CLOCK_STOCK)):
        require(struct.unpack_from('<I', eg0, site - BASE)[0] == stock, f'stock daily folder site {site:#x}')
        w = struct.unpack_from('<I', eg1, site - BASE)[0]
        require(w >> 26 == 0b000101, f'daily folder site {site:#x} is not a branch')
        d = w & 0x3FFFFFF
        df_entries[site] = site + ((d - (1 << 26) if d & (1 << 25) else d) << 2)
    df_lo = df_entries[DF_MOUNT_SITE]
    iv_hi = df_lo
    while iv_hi > iv_lo and not any(eg1[iv_hi - 4 - BASE:iv_hi - BASE]):
        iv_hi -= 4
    require(iv_hi > iv_lo and df_lo - iv_hi < 16 and not any(eg1[iv_hi - BASE:df_lo - BASE]), 'daily folder code placement')
    require(not any(eg1[draw - BASE + fmt + 80:iv_lo - BASE]) and min(iv_targets.values()) == iv_lo and
            not any(eg1[0x8A2F00:0x8A3000]), 'interval code placement, or the zero state is not zero')
    iv_rows = disasm(eg1[iv_lo - BASE:iv_hi - BASE], iv_lo)
    require(len(iv_rows) == (iv_hi - iv_lo) // 4, 'interval code does not decode')
    allowed = set().union(*(b for _, b in IV_HOOKS.values()))
    for a, m, o in iv_rows:
        require(m not in ('br', 'blr', 'bl', 'svc', 'msr', 'sys', 'eret', 'ret') and not m.startswith('st'),
                f'interval code: {m} at {a:#x}')
        if m == 'b' or m.startswith('b.') or m in ('cbz', 'cbnz', 'tbz', 'tbnz'):
            tgt = int(o.split()[-1], 16)
            require(iv_lo <= tgt < iv_hi or tgt in allowed, f'interval code: branch at {a:#x} to {tgt:#x}')
    consts = set()
    for i, (a, m, o) in enumerate(iv_rows):
        if m == 'mov' and o.startswith('x9, #') and i + 3 < len(iv_rows):
            v = int(o.split('#')[1], 16)
            for k in (1, 2, 3):
                mk, ok = iv_rows[i + k][1:]
                v |= int(ok.split('#')[1].split(',')[0], 16) << int(ok.split('lsl #')[1])
            consts.add(v)
    require(consts == {IV_BLOCK}, f'interval code: addresses {[hex(c) for c in consts]}')
    for site, (stock_w, new_w) in IV_WORDS.items():
        require(struct.unpack_from('<I', eg0, site - BASE)[0] == stock_w and
                struct.unpack_from('<I', eg1, site - BASE)[0] == new_w, f'interval timer edit {site:#x}')
    cf_lo, cf_hi = draw, draw + fmt
    cf_rows = disasm(gui[:fmt], cf_lo)
    require(len(cf_rows) == fmt // 4, 'custom frame code does not decode')
    cf_by = {a: (m, o) for a, m, o in cf_rows}
    for a, m, o in cf_rows:
        if m in ('b', 'bl') or m.startswith('b.') or m in ('cbz', 'cbnz', 'tbz', 'tbnz'):
            tgt = int(o.split()[-1], 16)
            require(cf_lo <= tgt < cf_hi or tgt in CF_STOCK_CALLS or (BASE + 0x8A0000 <= tgt < limit and m == 'bl'),
                    f'custom frame code: branch at {a:#x} to {tgt:#x}')
        require(m not in ('br', 'blr', 'svc', 'msr', 'sys', 'eret'), f'custom frame code: {m} at {a:#x}')
    # stores: only x21 (the grid output record, inside the hook), the working bytes (x9 = CF_RAM, zero gap), the stored
    # bytes (x9 = CF_STORE) and the stack
    consts, cur = [], None
    for a, m, o in cf_rows:
        if m == 'mov' and o.startswith('x9, #'):
            cur = int(o.split('#')[1], 16)
        elif m == 'movk' and o.startswith('x9, #') and cur is not None:
            parts = o.split('#')
            cur |= int(parts[1].split(',')[0], 16) << int(parts[2])
            if '#48' in o:
                consts.append(cur)
                cur = None
    require(set(consts) == {CF_RAM, CF_STORE}, f'custom frame code: addresses {[hex(c) for c in consts]}')
    require(not any(eg0[0x8A2F04:0x8A2F08]) and not any(eg1[0x8A2F04:0x8A2F10]), 'custom frame working bytes not in the zero gap')
    for a, m, o in cf_rows:
        if m.startswith('st') and 'sp' not in o:
            require(re.search(r'\[x(9|21)(, |\])', o), f'custom frame code: store {m} {o} at {a:#x}')
    # the hook: value 9 -> rectangle path, anything else -> displaced "sub w8, w22, #1" and back
    head = [(cf_by[draw + 4 * k][0], cf_by[draw + 4 * k][1]) for k in range(4)]
    require(head[0] == ('cmp', 'w22, #0x9') and head[1][0] == 'b.eq' and head[2] == ('sub', 'w8, w22, #0x1') and
            head[3][0] == 'b' and int(head[3][1], 16) == GRID_NEXT, f'grid hook head {head}')
    frame = int(head[1][1].split()[-1], 16)
    tail = next(a for a, m, o in cf_rows if a >= frame and m == 'b' and not cf_lo <= int(o, 16) < cf_hi)
    require(int(cf_by[tail][1], 16) == GRID_RECT and cf_by[tail - 4] == ('ldrh', 'w8, [x21, #0x1a]'), 'grid hook: rectangle path')
    require({o for a, m, o in cf_rows if frame <= a < tail and m == 'strh'} == {'w8, [x21, #0x1a]', 'w9, [x21, #0x16]', 'w9, [x21, #0xa]'},
            'grid hook: record fields written')
    # picker (state 0x1C4): page record copy with six rows, stock five unchanged, sixth row's OK -> grid value 9, state 0xB6
    require(struct.unpack_from('<Q', eg0, PICK_PAGE_PTR)[0] == 0xA028B9B00, 'stock state 0x1C4 page record')
    ppage = struct.unpack_from('<Q', eg1, PICK_PAGE_PTR)[0]
    spage = 0xA028B9B00 - 0xA02808000 + 0x4B13000
    require(BASE + CF_AREA[0] <= ppage < BASE + CF_AREA[1], 'picker page record outside the custom frame area')
    pr = eg1[ppage - BASE:ppage - BASE + 0x50]
    st = eg0[spage:spage + 0x50]
    require(pr[:0x10] == st[:0x10] and pr[0x22:] == st[0x22:] and struct.unpack_from('<H', pr, 0x20)[0] == 6 and
            struct.unpack_from('<H', st, 0x20)[0] == 5, 'picker page record copy')
    prows, pev = struct.unpack_from('<2Q', pr, 0x10)
    srows, sev = struct.unpack_from('<2Q', st, 0x10)
    require(eg1[prows - BASE:prows - BASE + 5 * 44] == eg0[srows - BASE:srows - BASE + 5 * 44] and
            eg1[pev - BASE:pev - BASE + 40] == eg0[sev - BASE:sev - BASE + 40], 'picker: stock rows / tables changed')
    r6 = struct.unpack_from('<11I', eg1, prows - BASE + 5 * 44)
    r0 = struct.unpack_from('<11I', eg0, srows - BASE)
    require(r6[1:4] == r0[1:4] and r6[5] == r0[5] and r6[7:] == r0[7:] and r6[4] == 0x101040 and r6[6] == 0x3F29,
            'picker: Custom frame row')
    t6 = struct.unpack_from('<Q', eg1, pev - BASE + 40)[0]
    t0 = struct.unpack_from('<Q', eg0, sev - BASE)[0]
    pick, k = set(), 0
    while True:
        e, a, g, tg = struct.unpack_from('<4Q', eg1, t6 - BASE + 32 * k)
        e0, a0, g0, tg0 = struct.unpack_from('<4Q', eg0, t0 - BASE + 32 * k)
        if a0 == PICK_OK:
            require((e, g, tg) == (e0, g0, 0xB6), 'picker: Custom frame OK transition')
            pick.add(a)
        else:
            require((e, a, g, tg) == (e0, a0, g0, tg0), f'picker: Custom frame transition {e0:#x}')
        if e0 == 0x3BB:
            break
        k += 1
    require(len(pick) == 1, 'picker: one pick action')
    pa = next(iter(pick))
    body = [cf_by[pa + 4 * j] for j in range(10)]
    end = next(j for j, (m, o) in enumerate(body) if m == 'b')
    require(body[end - 3:end] == [('mov', 'w0, #0x1a01'), ('movk', 'w0, #0x200, lsl #16'), ('mov', 'w1, #0x9')] and
            int(body[end][1], 16) == 0x403EC39C and all(m in ('mov', 'movk', 'strb') for m, o in body[:end]),
            f'picker: pick action {body[:end + 1]}')
    require(struct.unpack_from('<Q', eg0, PICK_CALLBACKS)[0] == PICK_ENTRY, 'stock picker entry callback')
    pe = struct.unpack_from('<Q', eg1, PICK_CALLBACKS)[0]
    pe_rows = [r for r in cf_rows if pe <= r[0] < pe + 16]
    require(cf_lo <= pe < cf_hi and [m for a, m, o in pe_rows] == ['stp', 'mov', 'bl'] + [pe_rows[3][1]] and
            int(pe_rows[2][2].split()[-1], 16) == PICK_ENTRY, 'picker entry wrapper must call the stock entry first')
    # picker name line / preview picture: the loads point at copies = stock table + (0x3F29, our string / safe-zone picture)
    for a, w0_ in PICK_LOADS.items():
        require(struct.unpack_from('<I', eg0, a - BASE)[0] == w0_, f'stock picker table load {a:#x}')
    def load(lo, hi, n, reg):
        wl, wh, wn = (struct.unpack_from('<I', eg1, x - BASE)[0] for x in (lo, hi, n))
        require(wl & 0xFFE0001F == 0xD2800000 | reg and wh & 0xFFE0001F == 0xF2A00000 | reg and wn & 0xFFE0001F == 0x52800001,
                f'picker table load shape at {lo:#x}')
        return ((wh >> 5) & 0xFFFF) << 16 | (wl >> 5) & 0xFFFF, (wn >> 5) & 0xFFFF
    for (lo, hi, n, reg, stock, cnt, extra) in ((0x40522794, 0x40522798, 0x405227A0, 21, 0x42B0D134, 5, None),
                                                (0x405226DC, 0x405226E4, 0x40522704, 20, 0x42B0D0D4, 12, 0x12EF)):
        t, k = load(lo, hi, n, reg)
        require(BASE + CF_AREA[0] <= t < BASE + CF_AREA[1] and k == cnt + 1, f'picker table copy {t:#x} / {k}')
        require(eg1[t - BASE:t - BASE + 8 * cnt] == eg0[stock - BASE:stock - BASE + 8 * cnt], 'picker table copy differs from stock')
        item, val = struct.unpack_from('<2I', eg1, t - BASE + 8 * cnt)
        require(item == 0x3F29 and (val == extra if extra else val >= 3137), 'picker table: Custom frame entry')
    # state 0xB6: parameter page (stock option-page callbacks 1..3, our entry / refresh; option table, edited actions)
    cb = struct.unpack_from('<Q', eg1, pm.STATE_TABLE + pm.STATE_SIZE * 0xB6 + 0x28)[0]
    page = struct.unpack_from('<Q', eg1, pm.STATE_TABLE + pm.STATE_SIZE * 0xB6 + 0x50)[0]
    require(struct.unpack_from('<2Q', eg0, pm.STATE_TABLE + pm.STATE_SIZE * 0xB6 + 0x28)[0] == 0xA028E8128,
            'stock state 0xB6 callbacks')
    require(all(BASE + CF_AREA[0] <= x < BASE + CF_AREA[1] for x in (cb, page)), 'state 0xB6 material outside the area')
    cbs = struct.unpack_from('<5Q', eg1, cb - BASE)
    require(cbs[1:4] == tuple(pm.NRAW_CALLBACKS[1:4]) and cf_lo <= cbs[0] < cf_hi and cf_lo <= cbs[4] < cf_hi and
            cf_by[cbs[0]][0] == 'stp' and cf_by[cbs[4]][0] == 'cbz', 'state 0xB6 callbacks')
    require(struct.unpack_from('<H', eg1, page - BASE + 0x20)[0] == 3, 'parameter page: three rows')
    ev = struct.unpack_from('<Q', eg1, page - BASE + 0x18)[0]
    tbls = set(struct.unpack_from('<3Q', eg1, ev - BASE))
    require(len(tbls) == 1, 'parameter page: one shared table')
    tb = next(iter(tbls))
    changed = {}
    for j in range(14):
        e, a, g, tg = struct.unpack_from('<4Q', eg1, tb - BASE + 32 * j)
        e0, a0, g0, t0_ = struct.unpack_from('<4Q', eg0, pm.NRAW_EVENTS + 32 * j)
        require((e, g) == (e0, g0), f'parameter page: event {e0:#x}')
        if (a, tg) != (a0, t0_):
            require(cf_lo <= a < cf_hi and (tg == t0_ or (a0 == pm.NRAW_OK and tg == 0x68C)), f'parameter page: {e0:#x}')
            changed[e0] = (a0, a)
    require(sorted(changed) == [0x283, 0x284, 0x285, 0x286, 0x28B, 0x29D, 0x29E, 0x2A0, 0x2AE], 'parameter page: edited events')
    # every changed action falls back to its stock action when not editing (up / down / back), or is cf_ok
    for e0, (a0, a) in changed.items():
        if a0 != pm.NRAW_OK:
            reach = {int(o.split()[-1], 16) for x, m, o in cf_rows if a <= x < a + 0x60 and m == 'b'}
            require(a0 in reach, f'parameter page: {e0:#x} action never reaches stock {a0:#x}')
    df = verify_daily_folder(eg0, eg1, df_lo)
    ai = verify_auto_iso(eg0, eg1)
    bc = verify_bank_carry(eg0, eg1, int(df['check'], 16))
    if precapture or pixelshift:
        require(set(pc) <= {w for r in report for w in r['windows']}, 'pre-capture / pixel-shift window unchanged')
    return dict(status='VERIFIED', precapture=bool(precapture), pixelshift=bool(pixelshift), lossless_he=bool(lossless_he), stop_budget_us=budget_us if precapture else None, changed_ranges=len(report), windows=sorted({w for r in report for w in r['windows']}),
                gate=hex(gate), native=hex(native[0]), link_wrappers=wrappers, custom_frame=dict(draw=hex(draw), pick=hex(pa), page=hex(page)), daily_folder=df, auto_iso=ai, bank_carry=bc, menu_switch=hex(menu_switch), output_sha256=sha(out_raw))


# h5 (= camera-tested o2): ISO held with Auto ISO on: main dial -> Auto ISO maximum, sub dial (P / A) -> minimum shutter
# speed, both shown in the live-view ISO / shutter fields through the shooting-state builder's display clamps.
AI_AREA = (0x89C000, 0x8A0000)
IP_PRESS, IP_PRESS_STOCK = 0x40D4CD14, 0xB90003BA        # hold tracker stores: must be stock (no swap in o2)
IP_RELEASE, IP_RELEASE_STOCK = 0x40D4CDE0, 0xB90003BF
IP_DIAL, IP_DIAL_STOCK = 0x40D4654C, 0xD101C3FF          # sub sp, sp, #0x70
OV_STATE_SITE, OV_STATE_STOCK = 0x40424D28, 0xB9400EC8   # ldr w8, [x22, #0xc]
OV_COLOR_SITE, OV_COLOR_STOCK = 0x4041F46C, 0xB9400E94   # ldr w20, [x20, #0xc]
OV_ISO_SITE, OV_ISO_STOCK = 0x40424D54, 0x394106C8       # ldrb w8, [x22, #0x41]
OV_MAP_AT, OV_ISO_MAP_AT = 0x89FF00, 0x89FF40
OV_DISP_STRINGS, OV_DISP_COUNT = 0x42AFA1A8, 85
ISO_KEYS = 0x42B04D6C
IP_HELD = 0xA0321EE08
IP_GUI_STATE, IP_RECALL_FLAG = 0xA0281DFCC + 0x60, 0xA0321EF84
AI_TABLES = ((0x43A19770, 29), (0x43A196D0, 20), (0x43A19858, 11))
AI_IDS = {0x218C, 0x700060A, 0x60017D7, 0x60017F4, 0x300060B, 0x2123, 0x200060E, 0x2000610}
AI_SET_IDS = [0x300060B, 0x200060E, 0x2000610]
MS_SITE, MS_SITE_STOCK = 0x40D2F094, 0x3400453C   # h0..h2 free-dial site: must be stock
MS_TABLE, MS_COUNT = 0x42B28508, 60
SET_ITEM_API = 0x410D61D0
GET_DS = 0x41012C84


def _branch_target(word, at):
    d = word & 0x3FFFFFF
    return at + ((d - (1 << 26) if d & (1 << 25) else d) << 2)


def _cstr(eg, a):
    o = a - BASE
    return eg[o:eg.index(b'\0', o)].decode()


def verify_auto_iso(eg0, eg1):
    """h5 checks, independent of the builder: four entry branches, replayed instructions, code shape, calls, item ids,
    stores, exits, both display maps re-derived from the stock tables, hold tracker and free dial stock."""
    for site in (MS_SITE, IP_PRESS, IP_RELEASE):
        require(eg1[site - BASE:site - BASE + 4] == eg0[site - BASE:site - BASE + 4], f'{site:#x} must be stock (h5)')
    sites = ((IP_DIAL, IP_DIAL_STOCK, 'sub sp, sp, #0x70'), (OV_STATE_SITE, OV_STATE_STOCK, 'ldr w8, [x22, #0xc]'),
             (OV_COLOR_SITE, OV_COLOR_STOCK, 'ldr w20, [x20, #0xc]'), (OV_ISO_SITE, OV_ISO_STOCK, 'ldrb w8, [x22, #0x41]'))
    entries = {}
    for site, stock, _ in sites:
        require(struct.unpack_from('<I', eg0, site - BASE)[0] == stock, f'stock instruction at {site:#x} differs')
        word = struct.unpack_from('<I', eg1, site - BASE)[0]
        require(word >> 26 == 0b000101, f'{site:#x} is not a branch')
        entries[site] = _branch_target(word, site)
        require(BASE + AI_AREA[0] <= entries[site] < BASE + OV_MAP_AT, f'{site:#x} branch target outside the code area')
    require(not any(eg0[AI_AREA[0]:AI_AREA[1]]), 'auto ISO area not free in the stock image')
    lo = BASE + AI_AREA[0]
    require(min(entries.values()) == lo, 'auto ISO code start')
    hi = BASE + BC_AREA[0]                    # h9: the bank carry block follows (verified on its own)
    while hi > lo and not any(eg1[hi - 4 - BASE:hi - BASE]):
        hi -= 4
    rows = disasm(eg1[lo - BASE:hi - BASE], lo)
    require(len(rows) == (hi - lo) // 4, 'auto ISO code does not decode')
    by = {a: (m, o) for a, m, o in rows}
    exits = {site + 4 for site, _, _ in sites}
    for site, _, text in sites:
        tail = [a for a, m, o in rows if m == 'b' and o == hex(site + 4)]
        m, o = text.split(' ', 1)
        require(len(tail) == 1 and by[tail[0] - 4] == (m, o), f'{site:#x}: stock instruction not replayed before the exit')
    consts, calls, ids, sets, cur, w0 = set(), set(), set(), [], None, None
    for a, m, o in rows:
        require(m not in ('br', 'blr', 'svc', 'msr', 'sys', 'eret', 'hvc', 'smc'), f'auto ISO code: {m} at {a:#x}')
        if m.startswith('st') and not re.search(r'\[sp(, #-?0x[0-9a-f]+)?\]!?$', o):
            require((m, o) in (('str', 'w0, [x22, #0xc]'), ('strb', 'w0, [x22, #0x41]'), ('strb', 'w0, [x22, #0x1ac]')),
                    f'auto ISO code: store {m} {o} at {a:#x}')
        if m in ('b', 'bl') or m.startswith('b.') or m in ('cbz', 'cbnz', 'tbz', 'tbnz'):
            tgt = int(o.split()[-1], 16)
            if m == 'bl' and not (lo <= tgt < hi):
                require(tgt in (GET_DS, SET_ITEM_API), f'auto ISO code: call at {a:#x} to {tgt:#x}')
                calls.add(tgt)
                ids.add(w0)
                if tgt == SET_ITEM_API:
                    sets.append(w0)
            elif m == 'b' and not (lo <= tgt < hi):
                require(tgt in exits, f'auto ISO code: branch at {a:#x} to {tgt:#x}')
                exits.discard(tgt)
            else:
                require(lo <= tgt < hi, f'auto ISO code: branch at {a:#x} to {tgt:#x}')
        if m == 'mov' and o.startswith('w0, #'):
            w0 = int(o.split('#')[1], 16)
        elif m == 'movk' and o.startswith('w0, #') and w0 is not None:
            w0 |= int(o.split('#')[1].split(',')[0], 16) << 16
        if m == 'mov' and re.match(r'x\d+, #', o):
            cur = int(o.split('#')[1], 16)
        elif m == 'movk' and re.match(r'x\d+, #', o) and cur is not None:
            parts = o.split('#')
            cur |= int(parts[1].split(',')[0], 16) << int(parts[2])
            if '#48' in o:
                consts.add(cur)
    require(not exits, f'auto ISO code: stock exits not reached {sorted(map(hex, exits))}')
    require(calls == {GET_DS, SET_ITEM_API}, f'auto ISO code calls {sorted(map(hex, calls))}')
    require(ids == AI_IDS, f'auto ISO code item ids {sorted(map(hex, ids))}')
    require(sets == AI_SET_IDS, f'auto ISO code set items {[hex(x) for x in sets]}')
    need = {IP_HELD, MS_TABLE, IP_GUI_STATE, IP_RECALL_FLAG, BASE + OV_MAP_AT, BASE + OV_ISO_MAP_AT} | {t for t, _ in AI_TABLES}
    require(need <= consts, f'auto ISO code: addresses missing {sorted(map(hex, need - consts))}')
    v = [struct.unpack_from('<i', eg1, MS_TABLE - BASE + 8 * k)[0] for k in range(MS_COUNT)]
    require(v[0] == 336 and v[-1] == -120 and v == sorted(v, reverse=True), 'minimum shutter speed table')
    for t, n in AI_TABLES:
        vals = [struct.unpack_from('<I', eg1, t - BASE + 8 * k)[0] for k in range(n)]
        require(vals[0] == 120 and vals[-1] == 360 and vals == sorted(vals), f'maximum sensitivity table {t:#x}')
    # shutter map: minimum table entry -> display index whose string is within 1/6 EV of the entry
    import math
    smap = eg1[OV_MAP_AT:OV_MAP_AT + MS_COUNT]
    for k, idx in enumerate(smap):
        require(2 <= idx < OV_DISP_COUNT, f'shutter map entry {k} out of range')
        t = _cstr(eg1, struct.unpack_from('<Q', eg1, OV_DISP_STRINGS - BASE + 8 * idx)[0])
        sec = float(t[:-1]) if t.endswith('"') else 1.0 / float(t)
        require(abs(math.log2(sec) + v[k] / 24.0) < 1 / 6, f'shutter map entry {k}: {t} for code {v[k]}')
    # ISO map: (maximum - 120) / 4 -> ISO display key; every key exists in the stock key table, its string within
    # 1/6 EV of the code for the codes the menu tables use
    keys = {struct.unpack_from('<I', eg1, ISO_KEYS - BASE + 8 * k)[0]: k for k in range(102)}
    imap = eg1[OV_ISO_MAP_AT:OV_ISO_MAP_AT + 61]
    used = sorted({x for t, n in AI_TABLES for x in (struct.unpack_from('<I', eg1, t - BASE + 8 * k)[0] for k in range(n))})
    hi_ev = {'Hi0.3': 1 / 3, 'Hi0.5': 1 / 2, 'Hi0.7': 2 / 3, 'Hi1.0': 1, 'Hi1.3': 4 / 3, 'Hi1.5': 3 / 2, 'Hi1.7': 5 / 3, 'Hi2.0': 2}
    strings = 0x4B13000 + (0xA028424B8 - 0xA02808000)      # data image copy of the ISO strings (RAM 0xA028424B8)
    for c in used:
        key = imap[(c - 120) // 4]
        require(key in keys, f'ISO map: key {key} for {c} not in the stock table')
        t = _cstr(eg1, struct.unpack_from('<Q', eg1, strings + 8 * keys[key])[0])
        ev = (8 + hi_ev[t]) if t in hi_ev else math.log2(float(t) / 100)
        require(abs(ev - (c - 120) / 24) < 1 / 6, f'ISO map: {t} for maximum {c}')
    require(not any(eg1[hi - BASE:BC_AREA[0]]), 'auto ISO area: bytes between its code and the bank carry block')
    require(not any(eg1[OV_MAP_AT + MS_COUNT:OV_ISO_MAP_AT]) and not any(eg1[OV_ISO_MAP_AT + 61:AI_AREA[1]]),
            'auto ISO area: bytes after the maps')
    return dict(entries={hex(k): hex(v) for k, v in entries.items()}, end=hex(hi), ids=sorted(map(hex, ids)))


# h9: carrier padding follows the banks; date check after a shooting menu bank switch
BC_AREA = (0x89D000, 0x89FF00)
BC_TABLE_AT = 0x89D400
BC_COPY_SITE, F_ITEM_COPY, F_SLOT_PTR = 0x410135C0, 0x410161F0, 0x410157E0
BC_NOTICE_SITE, BC_NOTICE_STOCK = 0x408703B4, 0xF81D0FF6
BC_SWITCHED = 0xA10002F22
BC_TICK_SITE, BC_TICK_STOCK = 0x40407718, 0xF81E0FF4
BC_TABLE = ((0x120B, 1), (0x1AC6, 3))


def verify_bank_carry(eg0, eg1, df_check):
    """h9 checks, independent of the builder: both sites, code shape (stock copy first with the caller's arguments,
    carry by the stock slot lookup only), calls, stores, constants, exit with the replayed instruction, the table."""
    w0 = struct.unpack_from('<I', eg0, BC_COPY_SITE - BASE)[0]
    require(w0 >> 26 == 0b100101 and _branch_target(w0, BC_COPY_SITE) == F_ITEM_COPY, 'stock item-copy call differs')
    require(struct.unpack_from('<I', eg0, BC_NOTICE_SITE - BASE)[0] == BC_NOTICE_STOCK, 'stock notice handler entry differs')
    require(not any(eg0[BC_AREA[0]:BC_AREA[1]]), 'bank carry area not free in the stock image')
    w1 = struct.unpack_from('<I', eg1, BC_COPY_SITE - BASE)[0]
    require(w1 >> 26 == 0b100101, 'bank carry: item-copy site is not a call (h9)')
    copy = _branch_target(w1, BC_COPY_SITE)
    w1 = struct.unpack_from('<I', eg1, BC_NOTICE_SITE - BASE)[0]
    require(w1 >> 26 == 0b000101, 'bank carry: notice handler entry is not a branch')
    notice = _branch_target(w1, BC_NOTICE_SITE)
    require(struct.unpack_from('<I', eg0, BC_TICK_SITE - BASE)[0] == BC_TICK_STOCK, 'stock shooting-screen tick entry differs')
    w1 = struct.unpack_from('<I', eg1, BC_TICK_SITE - BASE)[0]
    require(w1 >> 26 == 0b000101, 'bank carry: shooting-screen tick entry is not a branch (i1)')
    tick = _branch_target(w1, BC_TICK_SITE)
    lo, hi = BASE + BC_AREA[0], BASE + BC_TABLE_AT
    require(copy == lo and lo < notice < tick < hi, 'bank carry: entries outside the block')
    while hi > lo and not any(eg1[hi - 4 - BASE:hi - BASE]):
        hi -= 4
    rows = disasm(eg1[lo - BASE:hi - BASE], lo)
    require(len(rows) == (hi - lo) // 4, 'bank carry code does not decode')
    by = {a: (m, o) for a, m, o in rows}
    first = [by[copy + 4 * k] for k in range(8)]
    require(first == [('stp', 'x19, x30, [sp, #-0x40]!'), ('stp', 'x20, x21, [sp, #0x10]'), ('stp', 'x22, x23, [sp, #0x20]'),
                      ('mov', 'w19, w0'), ('mov', 'w20, w1'), ('mov', 'w21, w2'), ('bl', hex(F_ITEM_COPY)), ('mov', 'w22, w0')],
            'bank carry: stock item copy first, with the caller\'s arguments (x0..x3 untouched)')
    rets = [a for a, m, o in rows if m == 'ret']
    require(len(rets) == 2 and by[rets[0] - 16] == ('mov', 'w0, w22') and by[rets[1] - 12] == ('mov', 'w0, w20')
            and rets[0] < notice < rets[1],
            'bank carry: both wrappers return the stock result')
    consts, calls, cur, exits = set(), [], None, []
    for a, m, o in rows:
        require(m not in ('br', 'blr', 'svc', 'msr', 'sys', 'eret', 'hvc', 'smc'), f'bank carry code: {m} at {a:#x}')
        if m.startswith('st') and not re.search(r'\[sp(, #-?0x[0-9a-f]+)?\]!?$', o):
            require((m, o) in (('strb', 'w9, [x8]'), ('strb', 'wzr, [x8]'), ('strb', 'w9, [x8], #0x1'),
                               ('strb', 'w0, [x8, #0x4]'), ('strb', 'w9, [x8, #0x1]')) or
                    (a > tick and m == 'strb' and re.fullmatch(r'(w9|wzr), \[x10, #0x[2-6]\]', o)),
                    f'bank carry code: store {m} {o} at {a:#x}')
        if m in ('b', 'bl') or m.startswith('b.') or m in ('cbz', 'cbnz', 'tbz', 'tbnz'):
            tgt = int(o.split()[-1], 16)
            if m == 'bl' and not lo <= tgt < hi:
                require(tgt in (F_ITEM_COPY, F_SLOT_PTR, df_check), f'bank carry code: call at {a:#x} to {tgt:#x}')
                calls.append(tgt)
            elif not lo <= tgt < hi:
                require(m == 'b' and ((tgt == BC_NOTICE_SITE + 4 and by[a - 4] == ('str', 'x22, [sp, #-0x30]!')) or
                                      (tgt == BC_TICK_SITE + 4 and by[a - 4] == ('str', 'x20, [sp, #-0x20]!') and
                                       by[a - 8] == ('ldp', 'x0, x1, [sp], #0xa0'))),
                        f'bank carry code: branch at {a:#x} to {tgt:#x}')
                exits.append(tgt)
        if m == 'mov' and re.match(r'x\d+, #', o):
            cur = int(o.split('#')[1], 16)
        elif m == 'movk' and re.match(r'x\d+, #', o) and cur is not None:
            parts = o.split('#')
            cur |= int(parts[1].split(',')[0], 16) << int(parts[2])
            if '#48' in o:
                consts.add(cur)
        if m == 'adr':
            require(int(o.split()[-1], 16) == BASE + BC_TABLE_AT, f'bank carry code: adr at {a:#x}')
    require(calls == [F_ITEM_COPY, F_SLOT_PTR, F_SLOT_PTR, df_check, df_check], f'bank carry calls {[hex(c) for c in calls]}')
    require(sorted(exits) == sorted([BC_NOTICE_SITE + 4, BC_TICK_SITE + 4]), 'bank carry: one way back into each stock routine')
    require(by[tick] == ('stp', 'x0, x1, [sp, #-0xa0]!') and by[tick + 0x24] == ('str', 'x30, [sp, #0x90]'),
            'bank carry: the tick wrapper saves x0..x17 / x30')
    extra = consts - {BC_SWITCHED}
    require(len(extra) == 1, f'bank carry addresses {sorted(map(hex, consts))}')
    on = extra.pop() - 0xA0F800000 + 0x40200000 - BASE          # the RW alias of the row's ON text
    require(eg1[on:on + 16] == b'ON'.ljust(16, b'\0') and eg1[on - 16:on] == b'OFF'.ljust(16, b'\0') and 0x8A3000 <= on < 0x8A4000,
            'bank carry: the readout writes the daily folder row\'s ON text only')
    require(('cmp', 'w23, #0x600') in by.values() and ('and', 'w23, w21, #0xffffff') in by.values(),
            'bank carry: folder name (0x2000600) detection')
    require(('mov', 'w12, #0x600') in by.values() and ('movk', 'w12, #0x200, lsl #16') in by.values(),
            'bank carry: notice must carry the folder name')
    table = b''.join(struct.pack('<2I', i, n) for i, n in BC_TABLE) + bytes(8)
    require(eg1[BC_TABLE_AT:BC_TABLE_AT + len(table)] == table, 'bank carry table')
    require(not any(eg1[hi - BASE:BC_TABLE_AT]) and not any(eg1[BC_TABLE_AT + len(table):BC_AREA[1]]), 'bank carry area: other bytes')
    require(not any(eg1[0x8A2F22:0x8A2F23]), 'bank carry: switch flag not zero at boot')
    return dict(copy=hex(copy), notice=hex(notice), tick=hex(tick), end=hex(hi), table=[dict(item=hex(i), bytes=n) for i, n in BC_TABLE])


def verify_daily_folder(eg0, eg1, df_lo):
    """g0 checks, independent of the builder: code shape, calls, constants, stores, data, page / rows / table / callback."""
    df_hi = BASE + FS_GUI_END
    while df_hi > df_lo and not any(eg1[df_hi - 4 - BASE:df_hi - BASE]):
        df_hi -= 4
    rows = disasm(eg1[df_lo - BASE:df_hi - BASE], df_lo)
    require(len(rows) == (df_hi - df_lo) // 4, 'daily folder code does not decode')
    by = {a: (m, o) for a, m, o in rows}
    calls = {F_DATETIME, F_GET_BYTES, F_SET_BYTES, F_STORAGE_REFRESH, F_CLOCK_SET, DF_REFRESH_STOCK,
             pm.F_CHILD, pm.F_SET_TEXT, pm.F_SET_CONTENT, F_REDRAW}
    exits = {DF_MOUNT_BACK, DF_MOUNT_B + 4, DF_MOUNT_C + 4, DF_MOUNT_C_TAKEN}
    seen_calls, consts, cur, adrs = set(), set(), None, set()
    for a, m, o in rows:
        require(m not in ('br', 'blr', 'svc', 'msr', 'sys', 'eret', 'hvc', 'smc'), f'daily folder code: {m} at {a:#x}')
        if m in ('b', 'bl') or m.startswith('b.') or m in ('cbz', 'cbnz', 'tbz', 'tbnz'):
            tgt = int(o.split()[-1], 16)
            require(df_lo <= tgt < df_hi or tgt in calls or (m == 'b' and tgt in exits),
                    f'daily folder code: branch at {a:#x} to {tgt:#x}')
            if tgt in calls:
                seen_calls.add(tgt)
        if m == 'adr':
            adrs.add(int(o.split()[-1], 16))
        if m == 'mov' and re.match(r'x\d+, #', o):
            cur = int(o.split('#')[1], 16)
        elif m == 'movk' and re.match(r'x\d+, #', o) and cur is not None:
            parts = o.split('#')
            cur |= int(parts[1].split(',')[0], 16) << int(parts[2])
            if '#48' in o:
                consts.add(cur)
                cur = None
        if m.startswith('st') and 'sp' not in o:
            require(m == 'strb' and (re.fullmatch(r'(w9|wzr), \[x8\]', o) or o in ('w0, [x8, #0x4]', 'w0, [x8, #0x5]')),
                    f'daily folder code: store {m} {o} at {a:#x}')
    require(seen_calls == calls, f'daily folder code: calls {sorted(hex(c) for c in seen_calls)}')
    require(consts == {DF_RAM, DF_FILE, DF_PENDING, DF_DONE}, f'daily folder code: addresses {[hex(c) for c in consts]}')
    require(not any(eg1[0x8A2F20:0x8A2F28]), 'daily folder: pending / done / status bytes not zero at boot')
    require(eg1[DF_FILE - BASE:DF_FILE - BASE + 23] == b'DcfRecordControlInfo.c\0', 'daily folder: source-name argument')
    at = 0x3ED462C + (0xA03D5C028 - 0xA03D5BFFC)
    require(eg0[at:at + 4] == b'\x01\0\0\0' and eg1[at:at + 4] == b'\x01\0\0\0', 'daily folder: switch padding default')
    # mount entries: the shared check, then each site's replayed instruction and way back
    def at(k, base):
        return by[base + 4 * k]
    def target(site):
        w = struct.unpack_from('<I', eg1, site - BASE)[0]
        d = w & 0x3FFFFFF
        return site + ((d - (1 << 26) if d & (1 << 25) else d) << 2)
    ea, eb, ec = target(DF_MOUNT_SITE), target(DF_MOUNT_B), target(DF_MOUNT_C)
    require(ea == df_lo, 'daily folder: code starts with the card-mount entry')
    mc = int(at(0, ea)[1], 16)
    require(at(0, ea)[0] == 'bl' and at(1, ea) == ('b', hex(DF_MOUNT_BACK)), 'daily folder: mount entry A')
    require(at(0, eb) == ('bl', hex(mc)) and at(1, eb) == ('ldr', 'w0, [sp, #0x24]') and at(2, eb) == ('b', hex(DF_MOUNT_B + 4)),
            'daily folder: mount entry B (replayed ldr)')
    c1 = at(1, ec)
    require(at(0, ec) == ('bl', hex(mc)) and c1[0] == 'cbnz' and c1[1].startswith('w21, ') and at(2, ec) == ('b', hex(DF_MOUNT_C + 4))
            and by[int(c1[1].split()[-1], 16)] == ('b', hex(DF_MOUNT_C_TAKEN)), 'daily folder: mount entry C (replayed cbnz w21)')
    # h8: first mount since power-on only: done byte tested, set, then the h7 check
    g = [at(k, mc) for k in range(9)]
    gv = int(g[0][1].split('#')[1], 16) | sum(int(g[k][1].split('#')[1].split(',')[0], 16) << int(g[k][1].split('#')[2]) for k in (1, 2, 3))
    require(g[0][0] == 'mov' and g[0][1].startswith('x8, #') and all(g[k][0] == 'movk' and g[k][1].startswith('x8, #') for k in (1, 2, 3))
            and gv == DF_DONE and g[4] == ('ldrb', 'w9, [x8]') and g[5] == ('cbz', f'w9, {hex(mc + 28)}') and g[6] == ('ret', '')
            and g[7] == ('mov', 'w9, #0x1') and g[8] == ('strb', 'w9, [x8]'), 'daily folder: mount check runs on the first mount only (done byte)')
    mc += 36
    m0 = [at(k, mc) for k in range(12)]
    require(m0[0] == ('stp', 'x29, x30, [sp, #-0x10]!') and m0[1][0] == 'bl' and m0[6] == ('strb', 'w0, [x8, #0x4]') and
            m0[7] == ('cmp', 'w0, #0x2') and m0[8][0] == 'b.ne' and m0[9] == ('mov', 'w9, #0x1') and
            m0[10] == ('strb', 'w9, [x8]') and m0[11] == ('ldp', 'x29, x30, [sp], #0x10'),
            'daily folder: mount check (status byte, pending flag on "clock not set")')
    chk = int(m0[1][1], 16)
    require(by[chk] == ('stp', 'x19, x30, [sp, #-0x40]!'), 'daily folder: df_check entry')
    # df_clock: stock clock-set handler first, x0 kept, pending flag cleared before the check
    w = struct.unpack_from('<I', eg1, DF_CLOCK_SITE - BASE)[0]
    d = w & 0x3FFFFFF
    c0 = DF_CLOCK_SITE + ((d - (1 << 26) if d & (1 << 25) else d) << 2)
    cl = [at(k, c0) for k in range(17)]
    require(cl[0] == ('stp', 'x29, x30, [sp, #-0x20]!') and cl[1] == ('bl', hex(F_CLOCK_SET)) and cl[2] == ('str', 'x0, [sp, #0x10]')
            and cl[7] == ('ldrb', 'w9, [x8]') and cl[8][0] == 'cbz' and cl[9] == ('strb', 'wzr, [x8]')
            and cl[10] == ('str', 'x8, [sp, #0x18]') and cl[11] == ('bl', hex(chk)) and cl[12] == ('ldr', 'x8, [sp, #0x18]')
            and cl[13] == ('strb', 'w0, [x8, #0x5]') and cl[14] == ('ldr', 'x0, [sp, #0x10]')
            and cl[15] == ('ldp', 'x29, x30, [sp], #0x20') and cl[16] == ('ret', ''), 'daily folder: df_clock shape')
    tails = sorted(int(o.split()[-1], 16) for a, m, o in rows if m == 'b' and int(o.split()[-1], 16) in exits)
    require(tails == sorted(exits), 'daily folder: one way back per card-mount site')
    ids = [int(by[a + 4][1].split('#')[1].split(',')[0], 16) << 16 | int(o.split('#')[1], 16)
           for a, m, o in rows if m == 'mov' and o.startswith('w0, #') and a + 4 in by and by[a + 4][0] == 'movk']
    require(ids and set(ids) == {DF_NAME_ID}, 'daily folder: item ids')
    for c in (F_GET_BYTES, F_SET_BYTES):
        k = [a for a, m, o in rows if m == 'bl' and int(o.split()[-1], 16) == c]
        require(len(k) == 1 and (by[k[0] - 4][1] in ('w4, #0x0', 'w3, #0x1') or
                                 (by[k[0] - 4] == ('mov', 'w19, #0x4') and by[k[0] - 8][1] == 'w4, #0x0')), f'daily folder: call {c:#x}')
    rf = [a for a, m, o in rows if m == 'bl' and int(o.split()[-1], 16) == F_STORAGE_REFRESH]
    require(len(rf) == 1 and by[rf[0] - 4] == ('mov', 'w0, #0x10') and by[rf[0] - 8][1].split()[-1] == hex(F_SET_BYTES) and
            by[rf[0] + 4] == ('mov', 'w19, #0x6'), 'daily folder: name set, storage name cache refreshed (0x10), status 6 '
            '(i1: rename only, no new-folder step)')
    codes = [int(o.split('#')[1], 16) for a, m, o in rows if m == 'mov' and o.startswith('w19, #')]
    require(codes == [1, 2, 3, 4, 5, 6], f'daily folder: status codes {codes}')
    # data: month names and ON / OFF texts
    require(len(adrs) == 2, 'daily folder: data references')
    mo, tx = sorted(adrs)
    require(eg1[mo - BASE:mo - BASE + 48] == DF_MONTHS.ljust(48, b'\0') and tx == mo + 48 and
            eg1[tx - BASE:tx - BASE + 32] == b'OFF'.ljust(16, b'\0') + b'ON'.ljust(16, b'\0'), 'daily folder: data')
    require(0x8A3000 <= mo - BASE < 0x8A4000, 'daily folder data outside the records area')
    # page: copy of the stock record, four rows, the new row's table
    page = struct.unpack_from('<Q', eg1, DF_PAGE_PTR)[0]
    require(struct.unpack_from('<Q', eg0, DF_PAGE_PTR)[0] == DF_PAGE_STOCK and 0x8A3000 <= page - BASE < 0x8A4000, 'state 0x1E page')
    p0 = DF_PAGE_STOCK - 0xA02808000 + 0x4B13000
    old_page, new_page = eg0[p0:p0 + 0x50], eg1[page - BASE:page - BASE + 0x50]
    require(old_page[:0x10] == new_page[:0x10] and old_page[0x22:] == new_page[0x22:] and
            struct.unpack_from('<H', old_page, 0x20)[0] == 3 and struct.unpack_from('<H', new_page, 0x20)[0] == 4, 'page record')
    r0, e0 = struct.unpack_from('<2Q', old_page, 0x10)
    r1, e1 = struct.unpack_from('<2Q', new_page, 0x10)
    require(eg1[r1 - BASE:r1 - BASE + 132] == eg0[r0 - BASE:r0 - BASE + 132], 'stock rows copied')
    row = struct.unpack_from('<11I', eg1, r1 - BASE + 132)
    first = struct.unpack_from('<11I', eg0, r0 - BASE)
    require(row[1:7] == (0xFFFF, 0xFFFF, 0, 0x101009, 0xFFFF, DF_ITEM) and row[7:] == first[7:], 'new row')
    table_en = struct.unpack_from('<Q', eg1, 0x311C5A0 + 8)[0] - BASE
    blob_en = struct.unpack_from('<Q', eg1, 0x387AF58 + 8)[0] - BASE
    s0, s1 = struct.unpack_from('<2i', eg1, table_en + 4 * row[0])
    require(eg1[blob_en + s0:blob_en + s1].decode('utf-16le') == 'Name folders by date', 'new row label')
    require(eg1[e1 - BASE:e1 - BASE + 24] == eg0[e0 - BASE:e0 - BASE + 24], 'stock transition pointers')
    tbl = struct.unpack_from('<Q', eg1, e1 - BASE + 24)[0]
    src = struct.unpack_from('<Q', eg0, e0 - BASE + 16)[0]
    toggle, changed = None, []
    for j in range(16):
        n_ = struct.unpack_from('<4Q', eg1, tbl - BASE + 32 * j)
        o_ = struct.unpack_from('<4Q', eg0, src - BASE + 32 * j)
        if n_ != o_:
            require((n_[0], n_[2]) == (o_[0], o_[2]) and o_[3] == 0x22 and n_[3] == 0x68C, f'new row table: {o_[0]:#x}')
            toggle = toggle or n_[1]
            require(n_[1] == toggle, 'new row table: one action')
            changed.append(o_[0])
    require(o_[0] == 0x3BB and changed == [0x286, 0x28B, 0x29F, 0x2AE], 'new row table: OK events')
    require(df_lo <= toggle < df_hi and by[toggle] == ('stp', 'x19, x30, [sp, #-0x10]!') and by[toggle + 4] == ('ldr', 'x19, [x0]'),
            'toggle action')
    refresh = struct.unpack_from('<Q', eg1, DF_CALLBACK)[0]
    require(struct.unpack_from('<Q', eg0, DF_CALLBACK)[0] == DF_REFRESH_STOCK and df_lo <= refresh < df_hi and
            by[refresh] == ('stp', 'x19, x30, [sp, #-0x20]!') and by[refresh + 12] == ('bl', hex(DF_REFRESH_STOCK)) and
            ('bl', hex(refresh)) in [by[toggle + 4 * k] for k in range(16)] and
            ('b', hex(F_REDRAW)) in [by[toggle + 4 * k] for k in range(16)], 'refresh wrapper: stock refresh first; the toggle calls it, then the stock redraw')
    return dict(code=hex(df_lo), end=hex(df_hi), page=hex(page), toggle=hex(toggle), refresh=hex(refresh), check=hex(chk))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('stock', type=Path)
    ap.add_argument('output', type=Path)
    ap.add_argument('--version', required=True)
    ap.add_argument('--tag', required=True)
    ap.add_argument('--precapture', action='store_true', help='the output includes the toolkit pre-capture feature')
    ap.add_argument('--pixelshift', action='store_true', help='the output includes the toolkit pixel-shift merge')
    ap.add_argument('--lossless-he', action='store_true', help='with --precapture: built with --lossless-he')
    ap.add_argument('--stop-budget', type=float, default=STOP_BUDGET_US / 1e6, help='with --precapture: built with --stop-budget')
    a = ap.parse_args()
    print(json.dumps(verify(a.stock.read_bytes(), a.output.read_bytes(), a.version, a.tag, a.precapture, a.pixelshift,
                            a.lossless_he, round(a.stop_budget * 1e6)), indent=2))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, KeyError) as e:
        print(f'FAILED: {e}', file=sys.stderr)
        sys.exit(1)
