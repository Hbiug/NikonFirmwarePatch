# Pixel shift / stack merge (experimental, not camera-tested)

`bankmode.py --pixelshift --stack-merge` turns the toolkit's **Pixel shift merge** page (photo shooting menu) into
**Pixel shift / stack merge**. The page still merges pixel-shift groups into NEFX exactly as before. In addition it
merges a **series of ordinary NEFs** into one new **NEF**, either by the **mean** (`AVG`), by the **median**
(`MED`) or by a **weighted mean** with a weight ramp (`RAMP`: linear since k1, smooth and exponential since k2). This gives the look of a long exposure
(smooth water, streaked clouds, less noise) without an ND filter. The median also removes things that appear in only
a few frames (passers-by, a car, a bird). The ramp makes the trails of moving things fade in, fade out, or both.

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
| `100NCZ_8/DSC_0001 6 RAMP new` | the same series, weighted mean; OK chooses the ramp (below) | `DSC_0001_R??.NEF` (table below) |

OK selects rows; *Merge selected* starts; MENU cancels a running merge. *Select all unmerged* selects the pixel-shift
groups and the **mean** rows only (a median takes longer, a ramp needs a choice; select those yourself). A row shows
*merged* when its output exists; repeated merges are named `_AVG_2`, `_MED_2` ... Existing files are never changed.
`PSMERGE.LOG` on the card records each run (`stack mean` / `stack median` / `stack ramp <direction> <shape>` lines).

### Weighted mean (RAMP: k1 linear, k2 smooth and exponential)

Each OK on a RAMP row moves it one step through nine ramps and back to *not selected*:

UP LINEAR → UP SMOOTH → UP EXP → DOWN LINEAR → DOWN SMOOTH → DOWN EXP → BOTH LINEAR → BOTH SMOOTH → BOTH EXP → not
selected

(the multi-selector right acts as OK on this page and left leaves it, as in the stock menus, so neither is free for a
separate shape choice). The row shows *merged* when the output of the ramp it shows exists (unselected: when any
ramp's output exists).

The **direction** decides where the trail of a moving subject is strong:

| Direction | Trail | Position a / b of frame i (1..N) |
|---|---|---|
| UP | fades **in**: faint where the subject was first, strongest at its last position | a = i, b = N |
| DOWN | fades **out**: strongest at its first position, faint at its last | a = N+1−i, b = N |
| BOTH | faint at both ends, strongest in the middle | a = min(i, N+1−i), b = ⌈N/2⌉ |

The **shape** decides how the weight follows the position t = a / b:

| Shape | Weight | Look | Outputs (UP / DOWN / BOTH) |
|---|---|---|---|
| LINEAR | a (1 … N) | even fade; the faint end looks cut off on screen (the display curve lifts low values: the faintest of 20 frames, 5 % weight, shows at about 26 % brightness), the strong end stops sharply | `_RUP` / `_RDN` / `_RBT` |
| SMOOTH | 256 · (3t² − 2t³) | eased at both ends: the faint end fades out softly (faintest of 20 frames ≈ 0.8 % weight), no sharp edge at the strong end | `_RUS` / `_RDS` / `_RBS` |
| EXP | 256 · e^(−4(1−t)) | bright head with a long, faint tail (the weight halves about every 17 % of the stack, the tail ends near 2 %) | `_RUE` / `_RDE` / `_RBE` |

Weights for 20 frames (UP; DOWN is the same reversed):

| Shape | Frame 1 … 20 |
|---|---|
| LINEAR | 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 |
| SMOOTH | 2 7 16 27 40 55 72 90 109 128 147 166 184 201 216 229 240 249 254 256 |
| EXP | 6 7 9 10 13 16 19 23 28 35 42 52 63 77 94 115 141 172 210 256 |

The output is Σ wᵢ·xᵢ / Σ wᵢ, rounded, so static parts of the scene keep exactly the brightness they have in the plain
mean; only things that move or change get the ramp. Noise is reduced less than by the plain mean (20 frames: like
about 15 equal frames for LINEAR, 14 for SMOOTH, 10 for EXP, whose weight sits in the last few frames). With few
frames the steps between frames stay visible whatever the shape; the ramps are meant for longer series (10 frames and
more). The shapes have fixed parameters; there is no setting for them.

The unit is built without floating point (`-mgeneral-regs-only`): SMOOTH is computed exactly with integers, EXP from a
65-entry table of e^(−x) with linear interpolation (within 1/256 of the exact weight). Every weight is 1 … 256, so the
weighted sum of up to 256 frames fits 32 bits even for 16-bit samples.

## How it works

| Step | Detail |
|---|---|
| Scan | Both cards, every `DCIM` folder, files in name order. Pixel-shift frames (maker note 0x5E mode 1-4) form groups as before. Every other Z8 NEF is probed (shutter count 0xA7, serial, DateTimeOriginal, black level, crop, dimensions, exposure); usable ones join the newest series when they continue it. Single photos take no table space. If the tables are full, further series frames are dropped (counted in the log); pixel-shift groups are never affected. |
| Mean | In bands of 256 rows (halved until the memory is found): every frame is opened, its decoder continues through the band into a 32-bit sum, the file is closed. Memory and open files do not grow with the number of frames. |
| Weighted mean | As the mean, each frame's samples multiplied by its weight (1 … 256) before they are added; the rounded sum is divided by the sum of the weights (at most 65,536, so a 32-bit sum never overflows). |
| Median | Same bands, but every frame's 16-bit rows of the band are kept (band × width × frames × 2 bytes; the band shrinks to fit), then the median of each sample is selected (insertion sort up to 12 frames, quickselect above; even counts take the rounded mean of the two middle values). |
| Encode / write | `lexp_enc.c`, the exact inverse of the toolkit's lossless decoder. Frame 1's bytes up to the raw strip, the new strip, the strip byte count patched; written to `LEXP_TMP.TMP` and renamed when complete. |

Code: `z8merge/src` = the toolkit v0.4.0 pixel-shift sources (unchanged merge engine) with `group.c`, `job.c`,
`browser*.c/.inc`, `ui_strings.h` extended and `lexp_enc.c`, `lexp_job.c` added. It is compiled with clang at build
time into the pixel-shift code cave (0x40990000..0x409D8000, about 147 KB of 288 KB) **in place of the reviewed
pixel-shift binary**; the reviewed AF kernel binary is kept. So the pixel-shift part of this build is the toolkit's
source compiled with another compiler, not the toolkit's reviewed bytes.

## Build and verify

```sh
python bankmode.py "/path/to/Z_8_0311.bin" --version 04.20 --tag k2 --precapture --lossless-he --stop-budget 3 \
  --pixelshift --stack-merge --output build/merge
python verify_bankmode.py "/path/to/Z_8_0311.bin" build/merge/Z_8_0420.bin --version 04.20 --tag k2 --precapture \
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
- Weighted mean (k1): `host_job cycle` checks the page's selection controller (OK cycles up → down → both → off, the
  confirmed target carries the ramp, *Select all unmerged* never takes a ramp or median row) and that the job refuses
  a ramp row without a ramp and another row with one. `runramp up|down|both` on series of 6, 3 and 20 frames:
  every `_RUP/_RDN/_RBT.NEF` equals a separately written rounded weighted mean (**0 differing samples** in all nine);
  checking an UP output against the DOWN weights reports 45.5 million differences (the check can fail); mean and median
  outputs unchanged; per-ramp *merged* flags; outputs not rescanned. In the frame-1 clipped corner the ramp shows its
  direction: UP 1712, BOTH 2353, DOWN 5499 (plain mean 3606).
- Ramp shapes (k2): `host_job weights` compares every integer weight (9 ramps × 2..256 frames, 296,055 weights) with a
  double-precision reference: LINEAR and SMOOTH identical, EXP within ±1/256 (3,280 weights differ by 1); every weight
  1..256, every sum ≤ 65,536. `cycle`: OK goes through the nine ramps and back to off; the target carries code 5
  (DOWN SMOOTH). `runramp all` on series of 6, 3 and 20 frames: the k1 linear outputs count as merged (no new linear
  job), 18 new outputs, all **0 differing samples** (SMOOTH against the double reference, EXP against its integer
  weights); the k1 linear outputs still check; all nine *merged* bits set.
- Pixel-shift merging itself is not run on the host (its AF kernel is AArch64 code).

Emulator (z8-qemu, original EX + k0 MAIN payload, native controls, 8 GiB `mkfs.exfat` card with synthetic series of
6 and 3 frames and a 4-shot pixel-shift group):

- Boot to the shooting screen, card mounted; the menu row reads *Pixel shift / stack merge*.
- The page lists `DSC_0060 4 shots`, `DSC_0020 3 AVG/MED`, `DSC_0001 6 AVG/MED`; *Select all unmerged* selects the
  pixel-shift group and the two AVG rows only.
- Merging `DSC_0020 3 AVG` and `DSC_0020 3 MED` in the camera firmware: *2/2 Done*; `DSC_0020_AVG.NEF` and
  `DSC_0020_MED.NEF` are **byte-identical** to the host outputs; the rescan shows both rows *merged* and does not take
  the outputs as new frames; `PSMERGE.LOG` reports status 0; `fsck.exfat` finds the card clean.
- k1 (same card): each series also lists a RAMP row; OK on `DSC_0020 3 RAMP` shows *RAMP UP*, again *RAMP DOWN*;
  merging it: *1/1 Done*, `DSC_0020_RDN.NEF` **byte-identical** to the host output, `stack ramp down` status 0 in the
  log; after the rescan the row shows *RAMP UP new* and *RAMP DOWN merged*; `fsck.exfat` clean.
- k2 (same card): the multi-selector **right** on the RAMP row acts as OK (*RAMP UP LINEAR*); further OKs show
  *RAMP UP EXP* and *RAMP DOWN EXP*; merging DOWN EXP: *1/1 Done*, `DSC_0020_RDE.NEF` **byte-identical** to the host
  output, `stack ramp down exp` status 0 in the log; `fsck.exfat` clean.
- Emulator timings are not camera timings. The pixel-shift merge was not run in the emulator.

## Limits

- Not tested on a camera: speed, memory available while the camera is in use and real cards are unknown. Expect
  several seconds per frame, more for a median.
- Each output is about the size of one frame.
- Thumbnails in the browser show the first frame only; camera playback shows the first frame's preview.
- Moving lights become dotted streaks (gaps between frames).
