#!/usr/bin/env python3
"""Synthetic Z 8 NEF container for the host tests (no Nikon data): the TIFF / Exif / Nikon maker-note tags the merge
scanner and decoder read, and a raw strip placeholder at the end of the file. `host_job fill` then writes a real
14-bit lossless strip into it with the merge's encoder. Values are plausible, not a camera's."""
import struct, sys

def ifd(entries, at, extra_at):
    """entries: (tag, type, count, bytes-or-int); returns (ifd bytes, extra bytes); values > 4 bytes go to extra."""
    entries = sorted(entries)
    out = struct.pack('<H', len(entries)); extra = b''
    for tag, typ, count, val in entries:
        if isinstance(val, int):
            val = struct.pack('<I', val) if typ == 4 else struct.pack('<HH', val, 0) if typ == 3 else bytes([val, 0, 0, 0])
        if len(val) <= 4:
            out += struct.pack('<HHI', tag, typ, count) + val.ljust(4, b'\0')
        else:
            out += struct.pack('<HHII', tag, typ, count, extra_at + len(extra)); extra += val
            if len(extra) % 2: extra += b'\0'
    return out + b'\0\0\0\0', extra

def build(path, shutter=1000, when=b'2026:12:16 10:00:00', width=8280, height=5520, seeds=(512, 512, 512, 512),
          shift=None):
    """shift = (index 1..4, start shutter count, folder, first file number): a frame of a 4-shot pixel-shift group."""
    rat = lambda a, b: struct.pack('<II', a, b)
    # maker note (offsets relative to its own TIFF header)
    mk_entries = [
        (0x0c, 5, 4, b''.join(rat(v, 256) for v in (512, 256, 256, 256))),              # white balance (8 longs)
        (0x1b, 3, 7, struct.pack('<7H', 0, width, height, width, height, 3, 2)),          # dimensions
        (0x1d, 2, 8, b'3000123\0'),                                                        # serial
        (0x3d, 3, 4, struct.pack('<4H', 1008, 1008, 1008, 1008)),                         # black level
        (0x45, 3, 4, struct.pack('<4H', 12, 8, 8256, 5504)),                              # crop
        (0x5e, 7, 28, b'0100' + (bytes([1, shift[0]]) + bytes(22) if shift else bytes(24))),  # mode 0 ordinary, 1 = 4 shots
        (0x96, 7, 10, bytes([0x46, 0x30]) + struct.pack('<4H', *seeds)),                  # lossless seeds block
        (0xa7, 4, 1, shutter),                                                            # shutter count
    ]
    if shift:
        index, start, folder, number = shift
        word = (folder << 19) | (number << 5) | 2                                         # slot A, NEF
        dx, dy = ((0, 0), (256, 0), (256, 256), (0, 256))[index - 1]
        mk_entries += [(0x56, 7, 16, b'0100' + struct.pack('<III', word, index, 1)),
                       (0x54, 7, 20, b'0100' + struct.pack('<iIiI', dx, 256, dy, 256))]
    mk_ifd_at = 8
    mk_ifd, mk_extra = ifd(mk_entries, mk_ifd_at, mk_ifd_at + 2 + 12 * len(mk_entries) + 4)
    maker = b'Nikon\0\x02\x11\0\0' + b'II*\0' + struct.pack('<I', 8) + mk_ifd + mk_extra
    # layout: header 8, IFD0, Exif IFD, raw sub-IFD, then extras, maker note, strip
    ifd0_at = 8
    n0 = 3; ifd0_size = 2 + 12 * n0 + 4
    exif_at = ifd0_at + ifd0_size + 16          # room for the model string after IFD0
    ne = 6; exif_size = 2 + 12 * ne + 4
    exif_extra_at = exif_at + exif_size
    exif_extra_len = 8 * 3 + 20
    maker_at = exif_extra_at + exif_extra_len
    sub_at = maker_at + len(maker) + (len(maker) % 2)
    ns = 11; sub_size = 2 + 12 * ns + 4
    sub_extra_at = sub_at + sub_size
    strip_at = (sub_extra_at + 64 + 15) // 16 * 16
    strip_bytes = 16
    i0, e0 = ifd([(0x110, 2, 10, b'NIKON Z 8\0'), (0x8769, 4, 1, exif_at), (0x14a, 4, 1, sub_at)], ifd0_at, ifd0_at + ifd0_size)
    ie, ee = ifd([(0x829a, 5, 1, rat(1, 125)), (0x829d, 5, 1, rat(80, 10)), (0x8827, 3, 1, 100),
                  (0x920a, 5, 1, rat(500, 10)), (0x9003, 2, 20, when), (0x927c, 7, len(maker), b'\0' * len(maker))],
                 exif_at, exif_extra_at)
    # the maker note entry points at maker_at, not into the extras
    ie = bytearray(ie)
    for k in range(ne):
        if struct.unpack_from('<H', ie, 2 + 12 * k)[0] == 0x927c:
            struct.pack_into('<I', ie, 2 + 12 * k + 8, maker_at)
    ee = ee[:exif_extra_len]
    isub, esub = ifd([(0x100, 4, 1, width), (0x101, 4, 1, height), (0x102, 3, 1, 14), (0x103, 3, 1, 34713),
                      (0x106, 3, 1, 32803), (0x10a, 3, 1, 1), (0x111, 4, 1, strip_at), (0x115, 3, 1, 1),
                      (0x117, 4, 1, strip_bytes), (0x828d, 3, 2, struct.pack('<2H', 2, 2)),
                      (0x828e, 1, 4, bytes([0, 1, 1, 2]))], sub_at, sub_extra_at)
    f = bytearray(strip_at + strip_bytes)
    f[0:8] = b'II*\0' + struct.pack('<I', ifd0_at)
    f[ifd0_at:ifd0_at + len(i0)] = i0; f[ifd0_at + len(i0):ifd0_at + len(i0) + len(e0)] = e0
    f[exif_at:exif_at + len(ie)] = ie; f[exif_extra_at:exif_extra_at + len(ee)] = ee
    f[maker_at:maker_at + len(maker)] = maker
    f[sub_at:sub_at + len(isub)] = isub; f[sub_extra_at:sub_extra_at + len(esub)] = esub
    open(path, 'wb').write(f)

if __name__ == '__main__':
    if len(sys.argv) > 2:      # <out> <index> <start shutter> <folder> <first number>
        i, st, fo, nu = map(int, sys.argv[2:6])
        build(sys.argv[1], shutter=st + i - 1, shift=(i, st, fo, nu))
    else:
        build(sys.argv[1])
