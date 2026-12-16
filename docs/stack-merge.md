# Pixel shift / stack merge (experimental, not camera-tested)

`bankmode.py --pixelshift --stack-merge` turns the toolkit's **Pixel shift merge** page (photo shooting menu) into
**Pixel shift / stack merge**. The page still merges pixel-shift groups into NEFX exactly as before. In addition it
merges a **series of ordinary NEFs** into one new **NEF**, either by the **mean** (`AVG`) or by the **median**
(`MED`). This gives the look of a long exposure (smooth water, streaked clouds, less noise) without an ND filter.
The median also removes things that appear in only a few frames (passers-by, a car, a bird).

**Status:** host-tested (exact mean and median on synthetic NEFs) and run end to end in the z8-qemu emulator (see
Tests). It has never run on a camera. If
you flash it, you do it at your own risk (see [LICENSE](../LICENSE) and [NOTICE](../NOTICE.md)).

## Shooting a series

1. Image area FX, image size L, NEF (RAW), 14-bit, **lossless compressed**. HE/HE★, DX and other sizes are skipped.
2. Fixed exposure: the same shutter speed, aperture, ISO and exposure compensation, the same image area and black
   level for the whole series (manual exposure is simplest). White balance may change (auto WB is fine): the output
   keeps the first frame's.
3. Tripod. Continuous release (C15, C30 ...) or the interval timer. Frames must be consecutive (shutter count +1
   each), in the same folder of the same card, at most 120 s apart, 2 to 256 frames. A series ends at the first frame
   that breaks one of these rules.

## Merging

Photo shooting menu › **Pixel shift / stack merge**. The camera scans both cards and lists:

| Row | Meaning | Output |
|---|---|---|
| `100NCZ_8/DSC_0060 4 shots new` | pixel-shift group (as before) | `DSC_0060_MERGED.NEFX` |
| `100NCZ_8/DSC_0001 6 AVG new` | series, mean | `DSC_0001_AVG.NEF` |
| `100NCZ_8/DSC_0001 6 MED new` | the same series, median (series of at most 64 frames) | `DSC_0001_MED.NEF` |

OK selects rows; *Merge selected* starts; MENU cancels a running merge. *Select all unmerged* selects the pixel-shift
groups and the **mean** rows only (a median takes longer; select it yourself). A row shows *merged* when its output
exists; repeated merges are named `_AVG_2`, `_MED_2` ... Existing files are never changed. `PSMERGE.LOG` on the card
records each run (`stack mean` / `stack median` lines).

The output is a standard Z8 NEF: the first frame's file with the raw image replaced by the rounded mean (or median)
of all frames, re-encoded with the camera's 14-bit lossless code. Everything else (EXIF, maker notes, embedded JPEG
preview) is the first frame's, so the camera's preview and the EXIF shutter speed are those of frame 1; raw converters
show the merged image. The result is rounded to 14 bits (invisible in practice).

## How it works

| Step | Detail |
|---|---|
| Scan | Both cards, every `DCIM` folder, files in name order. Pixel-shift frames (maker note 0x5E mode 1-4) form groups as before. Every other Z8 NEF is probed (shutter count 0xA7, serial, DateTimeOriginal, black level, crop, dimensions, exposure); usable ones join the newest series when they continue it. Single photos take no table space. If the tables are full, further series frames are dropped (counted in the log); pixel-shift groups are never affected. |
| Mean | In bands of 256 rows (halved until the memory is found): every frame is opened, its decoder continues through the band into a 32-bit sum, the file is closed. Memory and open files do not grow with the number of frames. |
| Median | Same bands, but every frame's 16-bit rows of the band are kept (band × width × frames × 2 bytes; the band shrinks to fit), then the median of each sample is selected (insertion sort up to 12 frames, quickselect above; even counts take the rounded mean of the two middle values). |
| Encode / write | `lexp_enc.c`, the exact inverse of the toolkit's lossless decoder. Frame 1's bytes up to the raw strip, the new strip, the strip byte count patched; written to `LEXP_TMP.TMP` and renamed when complete. |

Code: `z8merge/src` = the toolkit v0.4.0 pixel-shift sources (unchanged merge engine) with `group.c`, `job.c`,
`browser*.c/.inc`, `ui_strings.h` extended and `lexp_enc.c`, `lexp_job.c` added. It is compiled with clang at build
time into the pixel-shift code cave (0x40990000..0x409D8000, about 147 KB of 288 KB) **in place of the reviewed
pixel-shift binary**; the reviewed AF kernel binary is kept. So the pixel-shift part of this build is the toolkit's
source compiled with another compiler, not the toolkit's reviewed bytes.

## Build and verify

```sh
python bankmode.py "/path/to/Z_8_0311.bin" --version 04.20 --tag k0 --precapture --lossless-he --stop-budget 3 \
  --pixelshift --stack-merge --output build/merge
python verify_bankmode.py "/path/to/Z_8_0311.bin" build/merge/Z_8_0420.bin --version 04.20 --tag k0 --precapture \
  --lossless-he --stop-budget 3 --pixelshift --stack-merge
```

Needs clang with the aarch64 target. The verifier compiles `z8merge/src` again and requires every merge window to
hold exactly those bytes (a one-byte change in the code window is refused); with another compiler version the hash
differs. Expected with Ubuntu clang 18.1.3: see the README.

## Tests

`tests/stackmerge` (host, no camera):

- `med.c`-style check of the median selection against a full sort: 400,000 random cases, 2-64 values, many ties: no
  mismatch.
- `mk_synthetic_nef.py` writes a Z8-style NEF container (the tags the scanner and decoder read, no Nikon data);
  `host_job fill` writes a 14-bit lossless test strip into it; `host_job make` derives noisy series from it.
- On a two-card tree: series of 6, 3, 4 (card A) and 20 frames (card B) and a synthetic 4-shot pixel-shift group:
  the scan lists the pixel-shift group once and each series as AVG and MED; *select all* merges the pixel-shift and
  mean rows only; every `_AVG.NEF` equals the rounded mean and every `_MED.NEF` the median of its inputs (**0 differing
  samples** of 45.7 million each, the 20-frame median with the heap limited to 10 MB so the bands shrink); outputs are
  not taken as inputs by the next scan and are marked *merged* per kind. A corner clipped in one frame only stays in
  the mean and disappears in the median.
- Pixel-shift merging itself is not run on the host (its AF kernel is AArch64 code).

Emulator (z8-qemu, original EX + k0 MAIN payload, native controls, 8 GiB `mkfs.exfat` card with synthetic series of
6 and 3 frames and a 4-shot pixel-shift group):

- Boot to the shooting screen, card mounted; the menu row reads *Pixel shift / stack merge*.
- The page lists `DSC_0060 4 shots`, `DSC_0020 3 AVG/MED`, `DSC_0001 6 AVG/MED`; *Select all unmerged* selects the
  pixel-shift group and the two AVG rows only.
- Merging `DSC_0020 3 AVG` and `DSC_0020 3 MED` in the camera firmware: *2/2 Done*; `DSC_0020_AVG.NEF` and
  `DSC_0020_MED.NEF` are **byte-identical** to the host outputs; the rescan shows both rows *merged* and does not take
  the outputs as new frames; `PSMERGE.LOG` reports status 0; `fsck.exfat` finds the card clean.
- Emulator timings are not camera timings. The pixel-shift merge was not run in the emulator.

## Limits

- Not tested on a camera: speed, memory available while the camera is in use and real cards are unknown. Expect
  several seconds per frame, more for a median.
- Each output is about the size of one frame.
- Thumbnails in the browser show the first frame only; camera playback shows the first frame's preview.
- Moving lights become dotted streaks (gaps between frames).
