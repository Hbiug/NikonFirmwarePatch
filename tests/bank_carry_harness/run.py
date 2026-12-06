"""Instruction-level test of the bank carry (h9 / i2: the custom frame follows the Custom Settings bank; j0: with
"Name folders by date" on, bank loads keep the live folder name / number), under QEMU.

  python3 tests/bank_carry_harness/run.py BUILT_Z_8_0420.bin [--stock] [--qemu PATH]

Loads the patch's bank carry block from the EG image of the given package at its real address; the entry is the
target of the call at 0x410135C0 (the bank copy loop's item copy).  With --stock the official image is used: the call
goes to the stock item copy (here a stub), so the carry checks must fail (the harness's own negative control).
"""
import argparse, shutil, struct, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from z8prores.package import Package

BASE = 0x40160000
SLICES = [(0x409FD000, 0x409FE000)]
SITE = 0x410135C0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('package', type=Path)
    ap.add_argument('--stock', action='store_true', help='the package is the official one (negative control)')
    ap.add_argument('--qemu', default=shutil.which('qemu-system-aarch64') or 'qemu-system-aarch64')
    a = ap.parse_args()
    eg = Package(a.package.read_bytes()).eg
    w = struct.unpack_from('<I', eg, SITE - BASE)[0]
    d = w & 0x3FFFFFF
    entry = SITE + ((d - (1 << 26) if d & (1 << 25) else d) << 2)
    print(f'bc_copy {entry:#x}')
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        run = lambda *c: subprocess.run(c, check=True)
        run('clang', '--target=aarch64-none-elf', '-O1', '-ffreestanding', '-fno-builtin', '-fno-stack-protector',
            '-mgeneral-regs-only', '-mstrict-align', '-fno-pic', '-fno-asynchronous-unwind-tables',
            f'-DBC_COPY={entry:#x}UL', '-c', str(HERE / 'harness.c'), '-o', str(d / 'h.o'))
        run('ld.lld', '-T', str(HERE / 'link.ld'), '-o', str(d / 'h.elf'), str(d / 'h.o'))
        loaders = []
        for lo, hi in SLICES:
            f = d / f'{lo:x}.bin'
            f.write_bytes(eg[lo - BASE:hi - BASE])
            loaders += ['-device', f'loader,file={f},addr={lo:#x},force-raw=on']
        # 44 GB sparse RAM so the daily folder switch byte 0xA03D5C029 (j0 sync prefix) is addressable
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
