"""Instruction-level test of the g0 daily folder code ("Name folders by date"), under QEMU (virt, AArch64).

  python3 tests/daily_folder_harness/run.py BUILT_Z_8_0420.bin [--stock] [--qemu PATH]

Loads the patch's GUI-area code and records from the EG image of the given package at their real addresses (the stock
routines they call are stubs, see harness.c / link.ld).  The entry points are read from the image itself: the target
of the branches at the storage task's card-mount exit 0x4086405C and at the clock-set tail call 0x40CC8610 (h7; h6
hooked the file-creation wrapper 0x40F82730, g0..h5 the release folder check), the OK action of the Storage folder page's fourth row and the page's
refresh callback.  With --stock the official image is used: its call goes to the stock check and its page has no
fourth row, so the checks of the new behaviour must fail (the harness's own negative control).
"""
import argparse, shutil, struct, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from z8prores.package import Package
from z8prores import menu as pm

BASE = 0x40160000
SLICES = [(0x40A02000, 0x40A02F00), (0x40A03000, 0x40A04000), (0x409FD000, 0x409FE000)]
SITE, CLOCK_SITE, REFRESH_STOCK = 0x4086405C, 0x40CC8610, 0x40602C94
SITE_B, SITE_C = 0x408641D4, 0x4086AADC
BC_COPY_SITE, BC_NOTICE_SITE, BC_TICK_SITE = 0x410135C0, 0x408703B4, 0x40407718
PAGE_PTR = pm.STATE_TABLE + pm.STATE_SIZE * 0x1E + 0x50
CALLBACK = 0xA028E68A0 - 0xA02808000 + 0x4B13000 + 32


def data_off(v):
    return v - 0xA02808000 + 0x4B13000 if v >= 0xA02808000 else v - BASE


def entries(eg):
    w = struct.unpack_from('<I', eg, SITE - BASE)[0]
    d = w & 0x3FFFFFF
    pre = SITE + ((d - (1 << 26) if d & (1 << 25) else d) << 2)
    w = struct.unpack_from('<I', eg, CLOCK_SITE - BASE)[0]
    d = w & 0x3FFFFFF
    clock = CLOCK_SITE + ((d - (1 << 26) if d & (1 << 25) else d) << 2)
    refresh = struct.unpack_from('<Q', eg, CALLBACK)[0]
    page = data_off(struct.unpack_from('<Q', eg, PAGE_PTR)[0])
    toggle = REFRESH_STOCK
    if struct.unpack_from('<H', eg, page + 0x20)[0] == 4:
        tbl = struct.unpack_from('<Q', eg, data_off(struct.unpack_from('<Q', eg, page + 0x18)[0]) + 24)[0]
        for j in range(32):
            e, a = struct.unpack_from('<2Q', eg, data_off(tbl) + 32 * j)
            if e == 0x286:
                toggle = a
                break
    def tgt(site):
        w = struct.unpack_from('<I', eg, site - BASE)[0]
        d = w & 0x3FFFFFF
        return site + ((d - (1 << 26) if d & (1 << 25) else d) << 2)
    entries.b, entries.c = tgt(SITE_B), tgt(SITE_C)
    entries.bc_copy = tgt(BC_COPY_SITE)
    w = struct.unpack_from('<I', eg, BC_NOTICE_SITE - BASE)[0]
    entries.bc_notice = tgt(BC_NOTICE_SITE) if w >> 26 == 0b000101 else 0x40000000   # stock: no hook -> fault (negative control)
    w = struct.unpack_from('<I', eg, BC_TICK_SITE - BASE)[0]
    entries.bc_tick = tgt(BC_TICK_SITE) if w >> 26 == 0b000101 else 0x40000000
    return pre, clock, toggle, refresh


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('package', type=Path)
    ap.add_argument('--stock', action='store_true', help='the package is the official one (negative control)')
    ap.add_argument('--qemu', default=shutil.which('qemu-system-aarch64') or 'qemu-system-aarch64')
    a = ap.parse_args()
    eg = Package(a.package.read_bytes()).eg
    pre, clock, toggle, refresh = entries(eg)
    print(f'df_mount {pre:#x}, df_clock {clock:#x}, toggle {toggle:#x}, refresh {refresh:#x}')
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        run = lambda *c: subprocess.run(c, check=True)
        run('clang', '--target=aarch64-none-elf', '-O1', '-ffreestanding', '-fno-builtin', '-fno-stack-protector',
            '-mgeneral-regs-only', '-mstrict-align', '-fno-pic', '-fno-asynchronous-unwind-tables',
            f'-DDF_PRE={pre:#x}UL', f'-DDF_CLOCK={clock:#x}UL', f'-DDF_MOUNT_B={entries.b:#x}UL', f'-DDF_MOUNT_C={entries.c:#x}UL', f'-DBC_COPY={entries.bc_copy:#x}UL', f'-DBC_NOTICE={entries.bc_notice:#x}UL', f'-DBC_TICK={entries.bc_tick:#x}UL', f'-DDF_TOGGLE={toggle:#x}UL', f'-DDF_REFRESH={refresh:#x}UL', '-c',
            str(HERE / 'harness.c'), '-o', str(d / 'h.o'))
        run('ld.lld', '-T', str(HERE / 'link.ld'), '-o', str(d / 'h.elf'), str(d / 'h.o'))
        loaders = []
        for lo, hi in SLICES:
            f = d / f'{lo:x}.bin'
            f.write_bytes(eg[lo - BASE:hi - BASE])
            loaders += ['-device', f'loader,file={f},addr={lo:#x},force-raw=on']
        cmd = [a.qemu, '-M', 'virt,memory-backend=r0', '-cpu', 'max', '-m', '44G',
               '-object', 'memory-backend-ram,id=r0,size=44G,reserve=off', '-display', 'none', '-serial', 'stdio',
               '-monitor', 'none', '-semihosting', '-kernel', str(d / 'h.elf'), *loaders]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            out, code = r.stdout, r.returncode
            sys.stderr.write(r.stderr)
        except subprocess.TimeoutExpired as e:
            out = (e.stdout or b'').decode() + 'FAIL timeout\n'
            code = 1
    sys.stdout.write(out)
    failed = 'FAIL ' in out or code != 0
    if a.stock:
        print('negative control:', 'harness detects the stock behaviour' if failed else 'NOT DETECTED')
        sys.exit(0 if failed else 1)
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
