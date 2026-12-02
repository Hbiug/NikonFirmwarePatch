# Z8 menu-bank, focus shift and framing additions (`bankmode.py`)

This fork adds a separate build script, `bankmode.py`, which patches the official **Nikon Z8 C 3.11** firmware with a set of menu and shooting changes. It is **standalone**: it does not combine with the toolkit's four features (`prores`, `precapture`, `pixelshift`, `opengate-nraw`), because they share menu rows, a menu state and the free text area with each other and with this patch.

**Experimental firmware.** Same warning as the main toolkit: building or installing can cause data loss, card corruption or camera malfunction, and offline checks do not guarantee camera safety. Flash at your own risk. See [LICENSE](../LICENSE) and [NOTICE](../NOTICE.md).

## What it changes

Menu banks
- **Menu bank behavior** row at the end of the Setup menu: choose whether switching shooting menu banks auto-stores the current settings into the bank being left, a "save to bank" command, and **linking** the photo shooting menu bank and the Custom Settings bank so they switch together.
- **Release mode is stored per menu bank**, through the camera's real setting items.
- After a linked switch, both bank changes are announced (fixes a mismatch between the rear and top displays seen on the camera).
- **Bracketing burst button**: while held, bracketing is switched on.

Focus shift shooting
- **End point**: set the current focus position as the end of the series (Focus end point sub-page: Set / Clear). The camera then estimates the number of frames needed to reach it, shown on the focus shift page and on the focus step width slider. The end point is forgotten when the camera goes to standby.
- The focus shift page shows the end point distance and the **current focus distance** (corrected distance scale; estimate up to the lens's infinity position when no end point is set).
- **i menu start**: selecting the *Focus shift shooting* item in the i menu starts the series directly from live view.

Interval timer (e0, not camera-tested)
- **Intervals below 1 s**: Photo shooting menu › Interval timer shooting › Interval accepts **00:00'00"** (shoot as fast as the camera allows) and **0.1 s to 0.9 s** in 0.1 s steps (stock: 1 s minimum, plus a 0.5 s step hidden in the firmware). Set hours and minutes to 00, then go below 01 in the seconds column; the row shows 00:00'00.N". See [Interval timer below 1 s](#interval-timer-below-1-s-e0).

Storage folder (g0, not camera-tested)
- **Name folders by date**: Photo shooting menu › Storage folder gets a fourth row; OK switches it ON / OFF. With it ON, the first shot of each day goes into a new folder: the next free folder number with the day as its name, e.g. `101NOV28`, then `102NOV29` the next day. See [One folder per day](#one-folder-per-day-g0).

Framing grid
- **Custom frame**: Custom Settings > Grid type (photo) gets a sixth entry. Its page sets a **crop factor** from 1.00x to 1.50x (0.05 steps) and an **aspect ratio X:Y** (1–99 each; default 1.00x 3:2 = the whole frame). Live view draws the largest X:Y rectangle centred in the crop area. OK starts / ends editing a value, up / down / the dials change it, back stores it.

## Status

- Firmware built from this branch has been **flashed successfully onto a Nikon Z8**.
- The menu-bank changes were used on a camera during development (a link defect found there was fixed).
- The focus shift additions (end point, frame estimate, current focus distance, i-menu start) and the Custom frame grid have been **tested on the camera and work**. They were also checked offline (independent verifier, instruction-level harness, menus in a QEMU emulator).
- **e0 interval timer below 1 s: not tested on a camera.** Checked offline only: verifier, an instruction-level harness of the changed firmware routines, and the Interval page in the emulator (0.0 / 0.1 / 0.2 s steps, OK stores 0.1 s and 0 s, the page reopens on the stored 0.1 s, 01:00'00" still shows the stock form). The emulator cannot run a real interval series (its clock is not set).
- **g0 one folder per day: not tested on a camera.** Checked offline: verifier, instruction-level harness (22 checks, the stock image is detected), and the Storage folder page in the emulator (the row, OK toggles OFF → ON → OFF → ON). A shot could not be taken in the emulator (its capture path faulted, with the stock firmware as well).
- **h1 Auto ISO dials: not tested on a camera.** Checked offline: verifier, instruction-level harness (41 checks), and both features in the emulator (see [Auto ISO dials](#auto-iso-dials-h1)).
- A test raising Multiple exposure above 10 shots froze the camera ("busy") and was reverted; it is not in the current build.

## Build and verify

Requirements: Python 3.10+, `requirements.txt` (Capstone), and `llvm-objdump` for the verifier.

```sh
python bankmode.py "/path/to/Z_8_0311.bin" --version 04.20 --tag e0 --output build/bank
python verify_bankmode.py "/path/to/Z_8_0311.bin" build/bank/Z_8_0420.bin --version 04.20 --tag e0
```

With version 04.20 and tag e0 the output should be `Z_8_0420.bin` with SHA-256 `8ae3523b48b983e1defda5eb7f7a06e197035a0d363d88cafbf6ff1c41370c1b` (the d0 build, without the interval change, was `b8323e3f71ec6c865a9bb64b4440567b9c6a968f00582ae590f4cdf802b20f7a`). Tags are a lowercase letter plus a digit. Build from the official input each time; the output directory must not exist.

Developer harness (runs the patch code under QEMU against stubs; needs clang, ld.lld and qemu-system-aarch64):

```sh
python tests/bankmode_harness/run_harness.py --qemu /path/to/qemu-system-aarch64
python tests/bankmode_harness/run_harness.py --qemu /path/to/qemu-system-aarch64 --mutate <name>   # each mutation must fail
python tests/interval_harness/run.py build/bank/Z_8_0420.bin --qemu /path/to/qemu-system-aarch64     # e0 interval timer
python tests/interval_harness/run.py /path/to/Z_8_0311.bin --stock --qemu /path/to/qemu-system-aarch64  # must detect stock
```

No Nikon firmware, patched firmware or extracted firmware data is included in this repository; obtain the official input from Nikon yourself.

## Interval timer below 1 s (e0)

**Not tested on a camera.** What the stock firmware does, and what e0 changes:

| | Stock C 3.11 | e0 |
|---|---|---|
| Interval page (seconds column, kept in tenths of a second) | below 1 s, with hours and minutes at 0, the column steps by 0.5 s | steps by 0.1 s: 0.0, 0.1 … 0.9, 1, 2 … |
| OK on the page | stores hours, minutes, seconds and milliseconds (four setting items), milliseconds = 500 only for exactly 0.5 s; refuses 00:00'00" | milliseconds = tenths × 100 − seconds × 1000 (100 … 900); accepts 0 |
| Start | refuses a zero interval (error 0xB) | accepts it |
| A shot the camera is late for (busy with the previous one) | the interval is skipped and counts as taken | below 1 s: taken as soon as the camera is ready; 1 s and longer: stock |
| A due shot whose readiness check fails | skipped | below 1 s: waits and retries; 1 s and longer: stock |
| Time to the next shot (0x40FCAD00) | loops "next += interval" until it is in the future: never ends with 0 | returns max(next − now, 0) for a zero interval |
| Interval row | 00:00'00.5" for 0.5 s only | 00:00'00.N" below 1 s |

With 00:00'00" the camera starts the next interval as soon as the previous one is done, so the real rate is set by the shutter speed, the release (mechanical / electronic), image processing and the card. Without the late-shot change, a sub-second interval would mostly skip intervals (each skipped interval uses up one of the "number of intervals"), and a zero interval would end the series after the first interval or hang in the time-to-next loop.

| Interval page at 0.1 s | Interval timer shooting page |
|---|---|
| <img src="images/bankmode-interval-tenths.png" width="420" alt="Interval page, seconds column at 0.1" /> | <img src="images/bankmode-interval-row.png" width="420" alt="Interval timer page showing 00:00'00.1" /> |

Notes
- Other screens that show the interval (for example the remaining-time display while shooting) use whole seconds and show 00:00'00" below 1 s.
- The no-skip rule applies to every interval below 1 s, including the stock 0.5 s. It also applies to time-lapse video if its interval is below 1 s (the time-lapse page itself is unchanged).
- "Interval priority" still checks the interval against the exposure and refuses settings it cannot keep.

Firmware sites (all in 3.11 addresses): page step 0x405EB7F8, OK handler 0x405EBB14 / 0x405EBB28 / 0x405EBB34, Interval row text 0x405F5008..0x405F5024 (sub-second form only with hours and minutes at 0), start check 0x40FB2220, shot timing 0x40FBDEFC and 0x40FBDF5C, time to next shot 0x40FCAD3C (guard code after the Custom frame code in the GUI area). The harness `tests/interval_harness` runs the changed routines from the built image under QEMU with stubs for what they call (25 checks); run against the official image it detects the stock behaviour, including the endless loop.

## Lens change log (i0, diagnostic)

First step towards switching the menu bank automatically when a lens is mounted: this build only **records and shows** lens changes; it switches nothing.

- **Where:** Photo shooting menu › Focus shift shooting › Focus end point › (under Set / Clear): "Lens" (current lens name), "Serial no." (current lens serial number, or -- without lens data) and eight "Lens change" rows, newest first, each "#sequence serial name" (name cut to 15 characters).
- **How:** the lens serial number is lens parameter 4 (`0x4109E130(4)`, the value the Exif writer `0x4107B704` prints with `%-10u` as the lens serial number); the name is the Exif lens-model text at RAM `0xA045A56A8`. Every time the shooting screen's GUI tick runs (entry `0x40407718`, its first instruction `str x20, [sp, #-0x20]!` replayed), the serial is compared with the last one; a different value (or the first poll after power-on) appends an entry. No lens data is logged as serial 0.
- **Storage:** an 8-entry ring in the zero gap (text RW alias `0xA10002F20`: last serial, sequence, polled flag, entries of 24 bytes); zero at every power-on, so the log covers the current session only.
- **Code** at `0x409F9000` (free text between the pre-capture code and the Auto ISO code), with the sub-page's extended rows and transition pointers; the sub-page's refresh callback (state 0xB5, slot 4) is the new `ll_refresh`; row items `0x38D3…` (free), text slots 13…22.
- **Checks:** verifier (tick branch, code calls / stores / exit, state in the zero gap, sub-page rows and refresh); emulator (no lens there): boot poll logged #1 serial 0, two forced changes logged #2 / #3, page shows Lens / Serial no. 0 / #3 0, #2 0, #1 0, cursor and OK normal. **Not tested on a camera**; the lens name and a real serial can only be seen there.

Camera test asked: power on with a lens, open the page (expect #1 with that lens's serial and name), go back to shooting, change lenses a few times (and once with no lens), reopen: one entry per change, newest first, serial constant for a given lens.

Build: as h1 with `--tag i0`; expected `Z_8_0420.bin` SHA-256 `b2efe4921b0e62a6a88a29a7223f14daf074d52bafa7f3aac42829b433f92508`.

## Auto ISO dials (h1)

For A mode with Auto ISO (aperture chosen, shutter speed as a lower limit, ISO limited from above). Both changes apply only to photo mode **with Auto ISO on**; with Auto ISO off everything works as stock.

1. **Holding the ISO button edits the Auto ISO maximum sensitivity** (Photo shooting menu › ISO sensitivity settings › Auto ISO sensitivity control › Maximum sensitivity), shown in the stock ISO display. On the press the ISO setting is temporarily replaced by the maximum, so the ISO box shows the maximum; the main dial changes it with the stock steps (including Hi 0.3 … Hi 2.0). On the release the value reached becomes the maximum (at least ISO 100, at most Hi 2.0) and the ISO setting goes back to what it was before the press. While the button is held, the camera really uses the maximum as its ISO setting (the live exposure readout follows it).
   - ISO button + sub dial still switches Auto ISO on / off. If Auto ISO is switched off during the hold, nothing is restored: the ISO stays at the value shown, the maximum is unchanged.
   - Not swapped: movie mode, Auto ISO off at the press, and while a "Recall shooting functions" button is being configured (the stock routine edits that setting there).
   - If the camera is switched off while ISO is held, the ISO setting stays at the maximum value.
2. **In A mode, the free command dial sets the Auto ISO minimum shutter speed** (… › Minimum shutter speed) when Easy exposure compensation is Off. The free dial is the main dial, or the sub dial when Customize command dials › Swap main/sub › Exposure setting is on for A (the aperture is then on the main dial). The first click switches Minimum shutter speed from Auto to a manual value; each click moves one entry of the menu's list (1/32000 s … 30 s), one step faster per positive click, clamped at both ends. With Easy exposure compensation On or Reset, the free dial keeps its stock exposure compensation job. P, S and M are unchanged. **Not shown on screen** (see below).

h0 (superseded) stepped the maximum directly with ISO + main dial; it was not visible anywhere.

Firmware sites (3.11 addresses):
- Input task button-hold tracker `0x40D4CA68`: the held function id is kept at `0xA0321EE08` (ISO = 5). The press store `str w26, [x29]` at `0x40D4CD14` and the release store `str wzr, [x29]` at `0x40D4CDE0` become branches to the new code, which repeats the stock store and keeps x0..x17 / x30. Press with id 5: restore a swap still recorded (missed release), then, in photo (`0x218C` = 0) with Auto ISO on (`0x700060A`) and outside the recall-editing case (`0x60017D7` bit 4 with GUI state `[0xA0281DFCC + 0x60]` = 0x27, or with byte `0xA0321EF84` set), save IsoSense `0x7000201` and set the ISO to the maximum `0x300060B`. Release with id 5: if a swap is recorded and Auto ISO is still on, maximum = IsoSense (clamped 120..360) through the set-item API `0x410D61D0`, then the saved ISO back.
- Setting the ISO uses the stock ISO dial routine's own pieces: the table from `0x40D4E26C(&count)` (16-byte entries {type or 0x7FFFFFFF, value, …, enabled byte at +0xC}), the first enabled entry at or above the wanted value, IsoSenseType `0x7000200` (when the entry has a type) and IsoSense committed together through `0x40D52770(ids, values, n)`, and the routine's current index `0xA0321EFC4` updated so the next dial click steps from the new value.
- Swap state in the zero gap (text RW alias, zero at every boot): flag `0xA10002F10`, saved ISO `0xA10002F14`.
- The A-mode free dial: the input task's dial dispatcher `0x40D2EA54`, P/S/A/M branch: `0x40D2F094 cbz w28, 0x40D2F938` leaves when Easy exposure compensation (`0x2001713`, in w28) is Off. It becomes a branch to the new code: Easy EC on → the stock path at `0x40D2F098`; Off → (input-busy item `0x4004402` = 0, photo, exposure mode `0x2123` = A, Auto ISO on) the free dial delta (`w25` main, or `w23` sub when `0x2001A46` is set, the same choice as the stock easy EC call at `0x40D2F12C..0x40D2F17C`) steps `0x2000610` through the menu's table `0x42B28508` (60 entries, fastest first; shutter code 24 per EV, 0 = 1 s), sets `0x200060E` = 1 (manual) when it was Auto, and leaves at the stock exit `0x40D2F938`.
- The code is at `0x409FC000` (free text after the pre-capture cave; copied by the loader and executable, as the pre-capture code before it).

Checks: the verifier (three sites, code shape, calls, item ids, stores, exits); `tests/auto_iso_harness` (41 checks under QEMU with stubs: swap / restore values and ISO types, table index, disabled and out-of-range entries, clamps, Auto ISO off before or during the hold, movie, recall editing, other held functions, missed release, preserved registers; free dial: step sizes, clamps, swapped dials, P/S/movie/Auto ISO off; the stock image is detected). QEMU emulator (host-peer input): ISO held → the ISO display shows the maximum 25600, + main dial → Hi 0.3; released → ISO AUTO 100 again and the maximum stored as Hi 0.3 (320); held again → Hi 0.3 shown; Auto ISO switched off during a hold → ISO Hi 0.3 kept, no restore. Free dial: see h0's run (manual + 288 → 296 → 300 → 296, with the emulator's lens check bypassed in a debug copy). **Not tested on a camera.** The free-dial direction (positive click = faster) is a guess; it is one instruction to flip.

**Display of the minimum shutter speed:** not implemented. Investigated (2026-11-29): the ISO box while ISO is held is drawn by the GUI's live-view info renderer from copies of the shooting-state block (`0xA032CFC50`); the shutter field has no button and no box state in the stock firmware, so showing the minimum there for ~0.75 s needs new drawing code (not found yet).

Build:

```sh
python bankmode.py "/path/to/Z_8_0311.bin" --version 04.20 --tag h1 --precapture --lossless-he --stop-budget 3 --pixelshift --output build/bank-photo
python verify_bankmode.py "/path/to/Z_8_0311.bin" build/bank-photo/Z_8_0420.bin --version 04.20 --tag h1 --precapture --lossless-he --stop-budget 3 --pixelshift
python tests/auto_iso_harness/run.py build/bank-photo/Z_8_0420.bin --qemu /path/to/qemu-system-aarch64
```

Expected: `Z_8_0420.bin`, SHA-256 `19ca7b4ea681dd8562b3033dc6a9da977ded1ba0e1715e8e734ba4d738a0513d` (h0 was `9670098d7f2dc654c1270439dcaa4b0076a6ad24c2c63ff708d3dee1ee30b99e`).

## Pre-capture stop budget (g1)

`--stop-budget SECONDS` (with `--precapture`) changes the toolkit's sticky-stop time limit. In the reviewed v0.4.0 code a retained pre-capture NEF whose stock write call takes 1.5 s or longer creates `Z8PRESTP.BIN` on that card, and from then on every C15 / C30 frame on that card is recorded as JPEG (the file is never deleted by the camera). g1 uses **3 s**. A failed or missing NEF write still creates the file at once.

- The limit is `DEFAULT_BUDGET`, stored once per frame (`set32(q+0x68, DEFAULT_BUDGET)` in `precapture_tdec_release`) and compared by both write paths. It is compiled as byte stores; the patch changes the three `mov w8, #byte` immediates at `0x409F08CC / D4 / DC` (1,500,000 µs `60 E3 16` -> 3,000,000 µs `C0 C6 2D`; the fourth byte stays `strb wzr`). Nothing else in the pre-capture code changes; the verifier checks exactly these three words.
- **Delete `Z8PRESTP.BIN`** from the card root (both cards if used) after flashing: an existing stop file keeps the card on JPEG whatever the limit.
- A longer limit means a slow write is tolerated longer instead of stopping RAW; the camera waits for the buffer in the meantime (the stock buffer accounting is unchanged). The toolkit author's original configuration file accepted 0.2 .. 5 s.

Build:

```sh
python bankmode.py "/path/to/Z_8_0311.bin" --version 04.20 --tag g1 --precapture --lossless-he --stop-budget 3 --pixelshift --output build/bank-photo
python verify_bankmode.py "/path/to/Z_8_0311.bin" build/bank-photo/Z_8_0420.bin --version 04.20 --tag g1 --precapture --lossless-he --stop-budget 3 --pixelshift
```

Expected: `Z_8_0420.bin`, SHA-256 `25223ee464e36f4c62dea5f90ab1a3067b4184e6e0c9c191ff76469158a8cdc7`. Against g0 the EG differs only in those three words, the identity text and the CRC.

## One folder per day (g0)

Photo shooting menu › **Storage folder** › **Name folders by date** (new fourth row, under *Select folder from list*). OK switches it ON / OFF; the setting is global (not per bank) and survives power-off like the menu-bank switch (padding byte after item WbMovieSameStill; factory reset = OFF).

With it ON, at each still release the camera compares today's date, as `MMMDD` (`NOV28`), with the folder name setting (the five characters that *Rename* sets and that new folders get). When they differ (first shot of a new day), it
1. sets the folder name setting to `MMMDD`, and
2. runs the camera's own "new folder" step (the one the interval timer's *Starting storage folder › New folder* uses): the next free folder number.

The stock code then creates the folder when the first file is written, so the result is `101NOV28/DSC_0001.NEF`, `102NOV29/…`. Nothing is created on days without shots; no other state is kept (the comparison is with the name).

- **Folder names.** DCF (the card folder standard the camera follows) requires three digits 100–999 plus exactly five characters (A–Z, 0–9, _). So the name is `NNN` + `MMMDD`; a fully numeric `26_11_28` is not possible, and the year is not part of the name.
- **Which shots.** The hook is the stock still-release folder check (`0x4086A0CC`, "room for N files in the current folder", followed by the stock next-folder step when full), called from the two single / continuous release paths and the focus shift start. Whether the interval timer, RAW pre-capture and pixel-shift shooting pass through it was not traced. **Video recording is not covered**: no movie path calling this check was found.
- **Clock not set**: nothing happens. **Folder 999** (no next number): nothing happens (stock limit).
- **Select folder from list / by number** still work, but with the switch ON the next shot on a day whose name differs from the selected folder's moves on to a new folder. Turn the switch OFF to keep shooting into an older folder.
- **Emulator.** The menu row was checked in the emulator. An end-to-end shot was not: the emulator's NEF capture stopped with a device fault right after the shutter, with the stock firmware as well, before the release check was reached. The date / name / new-folder logic is covered by the instruction-level harness only.
- **File numbers** continue across folders (stock behaviour when the camera moves to a new folder; *File number sequence* settings apply as usual).

Build (on top of f3, see below):

```sh
python bankmode.py "/path/to/Z_8_0311.bin" --version 04.20 --tag g0 --precapture --lossless-he --pixelshift --output build/bank-photo
python verify_bankmode.py "/path/to/Z_8_0311.bin" build/bank-photo/Z_8_0420.bin --version 04.20 --tag g0 --precapture --lossless-he --pixelshift
python tests/daily_folder_harness/run.py build/bank-photo/Z_8_0420.bin --qemu /path/to/qemu-system-aarch64
python tests/daily_folder_harness/run.py /path/to/Z_8_0311.bin --stock --qemu /path/to/qemu-system-aarch64   # must detect stock
```

Expected output: `Z_8_0420.bin`, SHA-256 `7c66f4be8e6c77323627f3566dfb53cfadafbd2507d3255021f5c3bf92ab648f`. Without the toolkit features (`--tag g0` only): `e372b515b632e7eb715e3141034ee402b7f5ce58196be99c27c3cd0fada0408e`; with `--precapture` only: `957ad71feeb523c315c1f3f3f8b896d2490a0b61ba16780b7ff4b9ce0cb88170`.

**String fix in g0.** In f2 / f3 this patch's menu strings used ids 3137.., which overlap the toolkit's pixel-shift ids 3142..3146: in those builds the *Save current settings to bank* option read "Pixel shift merge" and four focus shift texts (*Focus end point*, *Clear end point*, the slider legend and an empty guide) were replaced by pixel-shift texts. From g0 this patch's strings start at 3153, after every toolkit feature's ids.

| Storage folder page | |
|---|---|
| <img src="images/bankmode-daily-folder-row.png" width="420" alt="Storage folder page with the Name folders by date row" /> | |

## With the toolkit's RAW pre-capture (f1, toolkit v0.4.0)

`bankmode.py --precapture` adds the RAW pre-capture of NikonFirmwarePatch **v0.4.0** (C15/C30 history and post-release frames follow ordinary Image quality, HE/HE★ RAW, FX and, new in v0.4.0, DX; lossless selections give HE★; description and known issues in the v0.4.0 [RAW/pre-capture guide](https://github.com/XinmiaoZhao/NikonFirmwarePatch/blob/v0.4.0/docs/raw-precapture.md)). In v0.4.0 pre-capture is part of the `photo-tools` group together with pixel shift; only the pre-capture part is taken. Build f1 = e0 + pre-capture v0.4.0 (the earlier f0 used v0.3.0 and is withdrawn).

- **Same code and edits as the toolkit.** The machine code is the reviewed v0.4.0 `resources/precapture.bin` (Release toolkit ZIP only, SHA-256 `6dc74ff5…44654`), copied to `resources/precapture-v0.4.0.bin`. `z8precapture_v040/` is the v0.4.0 adapter and source (hashes checked against the v0.4.0 `compiled.json`); `resources/precapture-v0.4.0.json` holds the 42 reviewed pre-capture rows of the v0.4.0 `photo-tools` recipe and the code's symbols. The generated edits must equal those rows, or the build stops.
- **No shared bytes.** None of the 42 pre-capture windows touches a byte this patch changes (v0.4.0 adds one hook to v0.3.0's: the HSFC image-area normaliser 0x41059C60, for DX). The text-copy boundary is computed once and covers both (pre-capture code 0x409F0000..0x409F847D, below this patch's code page 0x40A00000).
- **Checks.** `verify_bankmode.py --precapture` runs every menu-bank check and accepts only the reviewed pre-capture windows (old and new SHA-256 each); without the flag the file is rejected. Byte comparison: f1 equals e0 outside the pre-capture windows and equals the v0.4.0 toolkit's own `photo-tools` build (which its `verify.py` passes) inside them. The build boots in the emulator.
- **Not camera-tested as a combination.** Both touch the release path in different places (pre-capture: C15/C30 capture, image-area mode and NEF writing; this patch: release mode per bank, bracketing burst hold, focus shift and interval timing).

With version 04.20 and tag f1 the output is `Z_8_0420.bin`, SHA-256 `fd6c9d2be4691b70b3c9ff99149e4e5f73f556d6a5c96ba281d0fff2111963b5`.

## With the toolkit's pixel-shift merge (f2, toolkit v0.4.0)

`bankmode.py --pixelshift` adds the in-camera pixel-shift merge of NikonFirmwarePatch **v0.4.0** (Photo shooting menu › Pixel shift merge: merges 4/8/16/32-frame FX/L 14-bit lossless pixel-shift NEF groups on the cards into NEFX; v0.4.0 fixes complete groups missing from the list when a burst does not start at file number 0001, 2049 …; guide: [pixel shift](https://github.com/XinmiaoZhao/NikonFirmwarePatch/blob/v0.4.0/docs/pixelshift.md)). Build f2 = f1 + pixel shift (`--precapture --pixelshift`), i.e. the v0.4.0 `photo-tools` group on top of e0.

- **Same code and edits as the toolkit.** Reviewed v0.4.0 merge code (`pixelshift.bin`, SHA-256 `4c1df43e…bf0bb`) and AF kernel (`pixelshift-af.bin`, `b48022fe…bd3e7`) from the Release ZIP, copied to `resources/pixelshift-v0.4.0.bin` / `resources/pixelshift-af-v0.4.0.bin`; adapter and C source in `z8pixelshift_v040/` (source hashes checked; the adapter is identical to v0.3.0's); the 16 pixel-shift rows of the v0.4.0 `photo-tools` recipe in `resources/pixelshift-v0.4.0.json`. The generated edits must equal them.
- **Shared strings.** Its five menu strings (ids 3142..3146, 36 languages) go into this build's string tables with the menu-bank strings (one owner, the same layout as before at 0x408D0000 / 0x408E0000). Check: all 113,508 strings (36 languages × 3153 ids) resolve to the same text as in f1, except ids 3142..3146, which resolve to the same text as in the toolkit's own `photo-tools` build.
- **No other shared bytes.** Pixel shift uses photo menu row 45 (item 0x2C13), states 0x1D and 0xC5 and code at 0x40990000..0x409ECC84; this patch uses states 0xB5, 0xB6, 0x102, 0x1C4 and code from 0x40A00000; pre-capture is at 0x409F0000. Byte comparison: f2 equals f1 outside the pixel-shift windows and the string tables, and equals the toolkit's `photo-tools` build inside the pixel-shift windows. `verify_bankmode.py --precapture --pixelshift` passes.
- **Emulator:** the Pixel shift merge row appears and opens its browser (scan of the virtual card, no groups on it). A merge was not run in the emulator (no pixel-shift NEF set available).
- **Not camera-tested as a combination.**

With version 04.20 and tag f2 the output is `Z_8_0420.bin`, SHA-256 `5233736a83472025d0782b543daa7975f17265d9aaab1136efee324c33cb84f7`.

### Lossless as HE in C15/C30 (f3, `--lossless-he`)

v0.4.0 records RAW recording "lossless compressed" at HE★ in C15/C30 (its HN14; v0.3.0 recorded HE). `--lossless-he` (with `--precapture`) makes lossless record **HE** instead; HE★ and HE are unchanged. The reviewed code tests "HE★ or lossless" as `(item & ~2) == 1` in four places (Tenc request 0x409F0D04, E buffer size 0x409F0DD4, ready margin 0x409F0E94, remaining-count payload 0x409F1738): each `and wN, wN, #0xfffffffd` becomes `eor wN, wN, #2`, i.e. `item == 3`, the same rule as the source's own `NEG_LOSSLESS_HE` variant (v0.3.0 behaviour). Nothing is recompiled: the other 33,901 bytes of the code are the reviewed ones. The only other read of the item stores it in the frame's diagnostic record. `verify_bankmode.py --lossless-he` accepts exactly these four words (and the reviewed code everywhere else); f3 differs from f2 only in these 16 bytes and the checksum. Not camera-tested.

With version 04.20, tag f3 and `--precapture --lossless-he --pixelshift` the output is `Z_8_0420.bin`, SHA-256 `fe339c074f8a303416264cdd9b70ef50922cb923edb3a83efe7f9f9a601f8951`.

| Pixel shift merge row | |
|---|---|
| <img src="images/bankmode-pixelshift-row.png" width="420" alt="Photo shooting menu with the Pixel shift merge row" /> | |

The toolkit's ProRes feature cannot be combined: it uses the same menu state (0x102) and code page as this patch's sub-page. Open gate / N-RAW (v0.4.0 framing group) shares the string tables and the code area above 0x40970000 and has not been checked.
