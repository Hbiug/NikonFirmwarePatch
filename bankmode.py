#!/usr/bin/env python3
"""Build the Z8 menu-bank behaviour patch (auto-store switch, save command, link banks) from the official C 3.11 package.

It does not combine with the toolkit's ProRes feature (both use the same menu state 0x102 and text gap), nor, for
now, with pixel shift or open gate / N-RAW.  The toolkit's RAW pre-capture (v0.4.0, from its photo-tools group) can be added with
--precapture: it uses the reviewed v0.4.0 pre-capture code (resources/precapture.bin from the v0.4.0 Release toolkit,
copied to resources/precapture-v0.4.0.bin) and its reviewed edits (resources/precapture-v0.4.0.json), which touch no byte this patch changes (the text-copy boundary is computed for both).  Same safeguards as patch.py: exact official input, edits only
inside declared windows, new output directory, independent re-verification (verify_bankmode.py).
"""
import argparse
import binascii
import json
import os
import re
import struct
import sys
from pathlib import Path

sys.dont_write_bytecode = True
from z8prores.package import Package, PACKAGE_BYTES, require, require_official_input, sha
from z8prores.patcher import public_words
from z8patch import shared
from z8bankmode import patcher as bp

STOCK_EG_SHA = 'f85e0138e2f5e660ece8560de62e0d12cb795e0e14983e50f20b61dce906c46c'


PRECAPTURE_RECIPE = Path(__file__).resolve().parent / 'resources/precapture-v0.4.0.json'


# --lossless-he: v0.4.0 encodes RAW recording "lossless compressed" (1) at HE* in C15/C30 (its HN14; v0.3.0 used HE).
# The reviewed code tests "HE* or lossless" as (item & ~2) == 1 in four places (Tenc request, E size, ready margin,
# remaining-count payload); `and wN, wN, #0xfffffffd` -> `eor wN, wN, #2` makes each test item == 3 (HE* only), so
# lossless stays on the stock HE path, like HE (4) and like the source's own NEG_LOSSLESS_HE variant.
LOSSLESS_HE_WORDS = {0x409F0D04: (0x121E794A, 0x521F014A), 0x409F0DD4: (0x121E7908, 0x521F0108),
                     0x409F0E94: (0x121E7929, 0x521F0129), 0x409F1738: (0x121E7A10, 0x521F0210)}
PRECAPTURE_CODE_VA = 0x409F0000

# --stop-budget SECONDS: the reviewed code's DEFAULT_BUDGET (1.5 s, "about 3x the 18 MB write at 39 MB/s"): a retained
# pre-capture NEF whose stock write call takes that long creates Z8PRESTP.BIN (sticky stop: that card records JPEG
# from then on). The only place it is set is precapture_tdec_release, set32(q+0x68, DEFAULT_BUDGET), compiled as
# four byte stores; the three non-zero bytes come from `mov w8, #imm` (the fourth is `strb wzr, [x19, #0x6b]`).
# The record's budget is what both write paths compare (p->budget). Failed and missing writes still stop.
STOP_BUDGET_US = 1500000
STOP_BUDGET_WORDS = (0x409F08CC, 0x409F08D4, 0x409F08DC)     # mov w8, #byte0 / #byte1 / #byte2


def stop_budget(code, us):
    require(200000 <= us <= 10000000, 'stop budget must be 0.2 .. 10 s')
    out = bytearray(code)
    for k, at in enumerate(STOP_BUDGET_WORDS):
        o = at - PRECAPTURE_CODE_VA
        old = 0x52800008 | (((STOP_BUDGET_US >> (8 * k)) & 0xFF) << 5)
        require(struct.unpack_from('<I', out, o)[0] == old, f'pre-capture code word {at:#x} is not the reviewed one')
        struct.pack_into('<I', out, o, 0x52800008 | (((us >> (8 * k)) & 0xFF) << 5))
    require(out[0x900:0x904] == bytes.fromhex('7fae0139'), 'budget byte 3 store (strb wzr, [x19, #0x6b]) moved')
    return bytes(out)


def lossless_he(code):
    out = bytearray(code)
    for at, (old, new) in LOSSLESS_HE_WORDS.items():
        o = at - PRECAPTURE_CODE_VA
        require(struct.unpack_from('<I', out, o)[0] == old, f'pre-capture code word {at:#x} is not the reviewed one')
        struct.pack_into('<I', out, o, new)
    return bytes(out)


def add_precapture(img, eg, he_for_lossless=False, budget_us=STOP_BUDGET_US):
    """The toolkit v0.4.0 pre-capture (part of its photo-tools group): reviewed code bytes and reviewed edit list
    (resources/precapture-v0.4.0.json, taken from the v0.4.0 toolkit's compiled.json and combinations.json)."""
    from z8precapture_v040.patcher import edits
    recipe = json.loads(PRECAPTURE_RECIPE.read_text())
    path = PRECAPTURE_RECIPE.parent.parent / recipe['code']['resource']
    require(path.is_file(), f'Missing {recipe["code"]["resource"]}: copy resources/precapture.bin from the v0.4.0 '
                            'Release toolkit ZIP to that name')
    code = path.read_bytes()
    require(len(code) == recipe['code']['bytes'] and sha(code) == recipe['code']['sha256'],
            'Pre-capture code is not the reviewed v0.4.0 resources/precapture.bin')
    root = Path(__file__).resolve().parent
    for name, digest in recipe['code']['source_sha256'].items():
        local = root / name.replace('z8precapture/', 'z8precapture_v040/')
        require(sha(local.read_bytes()) == digest, f'{local.name} differs from the v0.4.0 source')
    rows = edits(code, recipe['symbols'])
    mine = [dict(offset=hex(e['offset']), bytes=len(e['new']), purpose=e['purpose'],
                 old_sha256=sha(eg[e['offset']:e['offset'] + len(e['new'])]), new_sha256=sha(e['new'])) for e in rows]
    require(mine == recipe['edits'], 'Pre-capture edits differ from the reviewed v0.4.0 recipe')
    if he_for_lossless or budget_us != STOP_BUDGET_US:
        changed = lossless_he(code) if he_for_lossless else code
        changed = stop_budget(changed, budget_us) if budget_us != STOP_BUDGET_US else changed
        rows = edits(changed, recipe['symbols'])
        require([(e['offset'], len(e['new'])) for e in rows] == [(int(r['offset'], 16), r['bytes']) for r in recipe['edits']],
                'Pre-capture windows moved')
    for e in rows:
        require(all(not (e['offset'] < o['end'] and o['offset'] < e['offset'] + len(e['new'])) for o in img.edits),
                f'Pre-capture edit {e["offset"]:#x} overlaps a menu-bank edit')
        img.put(e['offset'], e['new'], 'precapture: ' + e['purpose'] +
                (' (lossless -> HE: 4 words)' if he_for_lossless and e['purpose'] == 'pre-capture code' else '') +
                (f' (stop budget {budget_us / 1e6:g} s: 3 words)' if budget_us != STOP_BUDGET_US and e['purpose'] == 'pre-capture code' else ''))
    return dict(code_sha256=recipe['code']['sha256'], code_bytes=len(code), edits=len(rows),
                recipe='toolkit v0.4.0 pre-capture (photo-tools group)',
                lossless='HE' if he_for_lossless else 'HE* (v0.4.0)',
                lossless_he_words=[hex(a) for a in LOSSLESS_HE_WORDS] if he_for_lossless else [],
                stop_budget_us=budget_us, stop_budget_words=[hex(a) for a in STOP_BUDGET_WORDS] if budget_us != STOP_BUDGET_US else [])


PIXELSHIFT_RECIPE = Path(__file__).resolve().parent / 'resources/pixelshift-v0.4.0.json'


def add_pixelshift(img, eg, strings):
    """The toolkit v0.4.0 in-camera pixel-shift merge (part of its photo-tools group): reviewed code and AF kernel bytes,
    the v0.4.0 adapter (z8pixelshift_v040), edits equal to the reviewed rows (resources/pixelshift-v0.4.0.json); its
    five menu strings (ids 3142..3146) join this build's shared string tables."""
    from z8pixelshift_v040.patcher import build_main
    recipe = json.loads(PIXELSHIFT_RECIPE.read_text())
    root = Path(__file__).resolve().parent
    blobs = {}
    for key in ('code', 'af'):
        unit = recipe[key]
        path = root / unit['resource']
        require(path.is_file(), f'Missing {unit["resource"]}: copy resources/{"pixelshift-af" if key == "af" else "pixelshift"}'
                                '.bin from the v0.4.0 Release toolkit ZIP to that name')
        blobs[key] = path.read_bytes()
        require(len(blobs[key]) == unit['bytes'] and sha(blobs[key]) == unit['sha256'],
                f'{unit["resource"]} is not the reviewed v0.4.0 binary')
        for name, digest in unit['source_sha256'].items():
            local = root / name.replace('z8pixelshift/', 'z8pixelshift_v040/')
            require(local.is_file() and sha(local.read_bytes()) == digest, f'{name} differs from the v0.4.0 source')
    part, detail = build_main(eg, blobs['code'], recipe['symbols'], blobs['af'], strings)
    rows = sorted(part.edits, key=lambda e: e['offset'])
    mine = [dict(offset=hex(e['offset']), bytes=e['end'] - e['offset'], purpose='pixelshift: ' + e['purpose'],
                 old_sha256=sha(e['old']), new_sha256=sha(e['new'])) for e in rows]
    require(mine == recipe['edits'], 'Pixel-shift edits differ from the reviewed v0.4.0 recipe')
    for e in rows:
        require(all(not (e['offset'] < o['end'] and o['offset'] < e['end']) for o in img.edits),
                f'Pixel-shift edit {e["offset"]:#x} overlaps an earlier edit')
        img.put(e['offset'], e['new'], 'pixelshift: ' + e['purpose'])
    return dict(code_sha256=recipe['code']['sha256'], af_sha256=recipe['af']['sha256'], edits=len(rows),
                strings=list(range(3142, 3147)), recipe='toolkit v0.4.0 pixel shift (photo-tools group)')


MERGE_SOURCE = Path(__file__).resolve().parent / 'z8merge/src/ps8.c'
MERGE_CAVE, MERGE_LIMIT = 0x40990000, 0x409D8000           # the pixel-shift unit's cave
MERGE_TEXT = {
    'en': ('Pixel shift / stack merge',
           'Pixel shift: 4/8/16/32-shot groups into NEFX. Stack: series of 2-256 consecutive shots (FX, L, 14-bit '
           'lossless RAW, same settings, at most 120 s apart) into one NEF: AVG (mean) or MED (median, up to 64 '
           'shots). Existing files are kept. MENU returns. MENU cancels a running merge.',
           '\uefffSelect', '\uea82\uea83Back', 'Last merge result'),
}


def compile_merge(compiler='clang'):
    """The combined merge unit (z8merge/src: the v0.4.0 pixel-shift sources + the stack merge), compiled here."""
    import subprocess
    import tempfile
    from z8patch.compiled import FLAGS
    from z8patch.linker import link
    with tempfile.TemporaryDirectory(prefix='z8-merge-') as folder:
        obj = Path(folder) / 'merge.o'
        cmd = [compiler, *FLAGS, '-DPS11_REVIEW_LAYOUT=0x409ec800ull', '-c', str(MERGE_SOURCE), '-o', str(obj)]
        result = subprocess.run(cmd, capture_output=True, text=True)
        require(result.returncode == 0, 'Compiler failed: ' + result.stderr[-5000:])
        code, _sections, symbols, _relocations = link(obj.read_bytes(), MERGE_CAVE, MERGE_LIMIT, 'psm_menu_action')
    version = subprocess.check_output([compiler, '--version'], text=True).splitlines()[0]
    return code, symbols, version


def add_stack_merge(img, eg, strings, compiler='clang'):
    """Pixel shift + stack merge: the v0.4.0 pixel-shift adapter with the combined unit compiled from z8merge/src in
    place of the reviewed pixel-shift binary (the reviewed AF kernel is kept); English menu texts name both."""
    import z8pixelshift_v040.patcher as pp
    recipe = json.loads(PIXELSHIFT_RECIPE.read_text())
    af = (Path(__file__).resolve().parent / recipe['af']['resource']).read_bytes()
    require(len(af) == recipe['af']['bytes'] and sha(af) == recipe['af']['sha256'],
            f'{recipe["af"]["resource"]} is not the reviewed v0.4.0 binary')
    code, symbols, compiler_version = compile_merge(compiler)
    stock_text = dict(pp.MENU_TEXT)
    pp.MENU_TEXT.update(MERGE_TEXT)
    try:
        part, detail = pp.build_main(eg, code, symbols, af, strings)
    finally:
        pp.MENU_TEXT.clear()
        pp.MENU_TEXT.update(stock_text)
    rows = sorted(part.edits, key=lambda e: e['offset'])
    for e in rows:
        require(all(not (e['offset'] < o['end'] and o['offset'] < e['end']) for o in img.edits),
                f'Merge edit {e["offset"]:#x} overlaps an earlier edit')
        img.put(e['offset'], e['new'], 'merge: ' + e['purpose'])
    return dict(code_sha256=sha(code), code_bytes=len(code), cave=hex(MERGE_CAVE), end=hex(MERGE_CAVE + len(code)),
                compiler=compiler_version, af_sha256=recipe['af']['sha256'], edits=len(rows),
                strings=list(range(3142, 3147)), source='z8merge/src (v0.4.0 pixel shift + stack merge)')


def build(eg, version, tag, precapture=False, pixelshift=False, lossless_he_=False, budget_us=STOP_BUDGET_US,
          stack_merge=False):
    require(len(eg) == 81807711 and sha(eg) == STOCK_EG_SHA, 'Incompatible input: exact original C3.11 EG required')
    require(re.fullmatch(r'[a-z][0-9]', tag), 'Tag must be a lowercase letter and digit')
    public = public_words(version)
    shared.STRING_IDS['bank-store'] = (bp.STRING_FIRST, bp.STRING_COUNT)
    shared.STRING_IDS['focus-end'] = (bp.FS_STRING_FIRST, bp.FS_STRING_COUNT)
    shared.STRING_IDS['grid-frame'] = (bp.CF_STRING_FIRST, bp.CF_STRING_COUNT)
    strings = shared.Strings()
    img, detail = bp.build_main(eg, strings)
    if precapture:
        detail['precapture'] = add_precapture(img, eg, lossless_he_, budget_us)
    if pixelshift and stack_merge:
        detail['merge'] = add_stack_merge(img, eg, strings)
    elif pixelshift:
        detail['pixelshift'] = add_pixelshift(img, eg, strings)
    detail['shared_strings'] = strings.emit(img)
    detail['loader'] = shared.loader(img, ['pixelshift'] if pixelshift else [])
    text = f'{version}.{tag}'.encode()
    for at, raw, why in [(0xEB29FC, public, 'public version'), (0x14EAA90, text, 'runtime identity'),
                         (len(eg) - 11, text, 'trailer identity')]:
        img.put(at, raw, why)
    img.put(len(eg) - 2, binascii.crc_hqx(img.new[:-2], 0).to_bytes(2, 'big'), 'EG CRC16')
    result = bytes(img.new)
    require(binascii.crc_hqx(result, 0) == 0, 'Invalid final payload CRC')
    end, rows, preserved = 0, [], []
    for e in sorted(img.edits, key=lambda r: r['offset']):
        at = e['offset']
        require(end <= at and result[end:at] == eg[end:at], 'Change outside declared windows')
        if end < at:
            preserved.append(dict(start=end, end=at, sha256=sha(eg[end:at])))
        rows.append(dict(offset=at, bytes=len(e['new']), purpose=e['purpose'],
                         before_sha256=sha(e['old']), after_sha256=sha(e['new'])))
        end = e['end']
    require(result[end:] == eg[end:], 'Unlisted final change')
    return result, dict(feature='menu-bank-behavior', output_identity=text.decode(), edits=rows,
                        preserved_ranges=preserved, all_bytes_outside_edits_preserved=True, details=detail)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('firmware', type=Path, help='Official Nikon Z8 C 3.11 firmware (Z_8_0311.bin)')
    ap.add_argument('--version', default='04.20', help='Output version NN.NN (default 04.20)')
    ap.add_argument('--tag', default='b0', help='Internal revision suffix: lowercase letter plus digit (default b0)')
    ap.add_argument('--precapture', action='store_true',
                    help="Also add the toolkit v0.4.0 RAW pre-capture (needs resources/precapture-v0.4.0.bin, see README)")
    ap.add_argument('--lossless-he', action='store_true',
                    help='With --precapture: RAW recording "lossless compressed" records HE in C15/C30 (v0.4.0: HE*)')
    ap.add_argument('--stop-budget', type=float, default=STOP_BUDGET_US / 1e6, metavar='SECONDS',
                    help='With --precapture: write time that creates Z8PRESTP.BIN (reviewed code: 1.5 s; 0.2 .. 10)')
    ap.add_argument('--pixelshift', action='store_true',
                    help="Also add the toolkit v0.4.0 in-camera pixel-shift merge (needs resources/pixelshift-v0.4.0.bin and "
                         "resources/pixelshift-af-v0.4.0.bin, see README)")
    ap.add_argument('--stack-merge', action='store_true',
                    help='With --pixelshift: the merge page also merges series of ordinary NEFs by mean / median into a '
                         'NEF (z8merge/src compiled with clang in place of the reviewed pixel-shift binary)')
    ap.add_argument('--output', type=Path, required=True, help='New output directory; must not already exist')
    a = ap.parse_args()
    require(a.pixelshift or not a.stack_merge, '--stack-merge needs --pixelshift')
    require(a.firmware.is_file() and a.firmware.stat().st_size == PACKAGE_BYTES, 'Unsupported firmware length')
    require(not a.output.exists(), 'Output directory already exists; use a new directory')
    data = a.firmware.read_bytes()
    require_official_input(data)
    package = Package(data)
    require(a.precapture or not a.lossless_he, '--lossless-he needs --precapture')
    budget_us = round(a.stop_budget * 1e6)
    require(a.precapture or budget_us == STOP_BUDGET_US, '--stop-budget needs --precapture')
    eg, report = build(package.eg, a.version, a.tag, a.precapture, a.pixelshift, a.lossless_he, budget_us,
                       a.stack_merge)
    module_name = 'eg2070_' + a.version.replace('.', '') + a.tag + '.bi'
    packet, checked = package.replace_eg(eg, module_name)
    name = 'Z_8_' + a.version.replace('.', '') + '.bin'
    report['feature'] = '+'.join(['menu-bank-behavior'] + [n for n, on in (('precapture', a.precapture),
                                                                            ('pixelshift', a.pixelshift),
                                                                            ('stack-merge', a.stack_merge)) if on])
    report.update(status='BUILT', input_sha256=package.sha256, input_filename=a.firmware.name,
                  output_sha256=sha(packet), output_bytes=len(packet), output_filename=name,
                  output_eg_sha256=sha(eg), input_modules=package.modules, output_modules=checked.modules,
                  scope='Menu-bank behaviour option, link banks, per-bank release mode, bracketing burst hold, focus shift end point (distance on the page, sub-page to set / clear, current focus distance row, forgotten at standby), estimate (to the end point, else to the infinity position the lens reports), an i-menu start (the Focus shift shooting item starts the series) and a Custom frame photo grid (crop factor 1.00x-1.50x, aspect ratio X:Y); static and instruction-level checks, emulator menu runs; not all paths camera-tested')
    a.output.mkdir(parents=True, exist_ok=False)
    with (a.output / name).open('xb') as f:
        f.write(packet)
        f.flush()
        os.fsync(f.fileno())
    require(sha((a.output / name).read_bytes()) == report['output_sha256'], 'Output readback mismatch')
    with (a.output / 'SHA256SUMS.txt').open('x') as f:
        f.write(report['output_sha256'] + '  ' + name + '\n')
    with (a.output / 'manifest.json').open('x') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
        f.write('\n')
    print(json.dumps(dict(status=report['status'], output=str(a.output / name), sha256=report['output_sha256'],
                          output_identity=report['output_identity']), indent=2))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, ImportError, EOFError) as e:
        print(f'ERROR: {e}', file=sys.stderr)
        sys.exit(1)
