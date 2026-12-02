"""Instruction-level test of the h1 Auto ISO code, under QEMU (virt, AArch64).

  python3 tests/auto_iso_harness/run.py BUILT_Z_8_0420.bin [--stock] [--qemu PATH]

Loads the patch's code (0x409FC000..0x40A00000) and the stock minimum shutter speed table from the EG image of the
given package at their real addresses (the stock routines and continuations it reaches are stubs, see harness.c /
link.ld).  The entry points are read from the image itself: the targets of the branches at 0x40D4CD14, 0x40D4CDE0
and 0x40D2F094.  With
--stock the official image is used: the sites hold their stock instructions, so the entries are the sites themselves,
which are not loaded, and the checks must fail (the harness's own negative control).
"""
import argparse, shutil, struct, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from z8prores.package import Package

BASE = 0x40160000
SLICES = [(0x409FC000, 0x40A00000), (0x42B28000, 0x42B29000)]
PRESS_SITE, RELEASE_SITE, MS_SITE, DIAL_SITE = 0x40D4CD14, 0x40D4CDE0, 0x40D2F094, 0x40D4654C


def target(eg, site):
    w = struct.unpack_from('<I', eg, site - BASE)[0]
    if w >> 26 != 0b000101:
        return site
    d = w & 0x3FFFFFF
    return site + ((d - (1 << 26) if d & (1 << 25) else d) << 2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('package', type=Path)
    ap.add_argument('--stock', action='store_true', help='the package is the official one (negative control)')
    ap.add_argument('--qemu', default=shutil.which('qemu-system-aarch64') or 'qemu-system-aarch64')
    a = ap.parse_args()
    eg = Package(a.package.read_bytes()).eg
    pr, rl, ms, dl = target(eg, PRESS_SITE), target(eg, RELEASE_SITE), target(eg, MS_SITE), target(eg, DIAL_SITE)
    print(f'ISO hold press {pr:#x}, release {rl:#x}, free dial {ms:#x}')
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        run = lambda *c: subprocess.run(c, check=True)
        run('clang', '--target=aarch64-none-elf', '-O1', '-ffreestanding', '-fno-builtin', '-fno-stack-protector',
            '-mgeneral-regs-only', '-mstrict-align', '-fno-pic', '-fno-asynchronous-unwind-tables',
            f'-DDIAL_ENTRY={dl:#x}UL', f'-DPRESS_ENTRY={pr:#x}UL', f'-DRELEASE_ENTRY={rl:#x}UL', f'-DMS_ENTRY={ms:#x}UL', '-c', str(HERE / 'harness.c'), '-o', str(d / 'h.o'))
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
