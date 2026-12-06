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

Storage folder (j0, not camera-tested)
- **Name folders by date**: Photo shooting menu › Storage folder gets a fourth row (OK toggles ON / OFF). With it on, the first file of a new day goes into the next free folder number named after the date (`MMMDD`, e.g. `105DEC06`). The switch is **global** (not per bank), and while it is on the folder name and folder number no longer change when you switch shooting menu banks: every bank shoots into the current folder. Details: [One folder per day (j0)](#one-folder-per-day-j0).

Framing grid
- **Custom frame**: Custom Settings > Grid type (photo) gets a sixth entry. Its page sets a **crop factor** from 1.00x to 1.50x (0.05 steps) and an **aspect ratio X:Y** (1–99 each; default 1.00x 3:2 = the whole frame). Live view draws the largest X:Y rectangle centred in the crop area. OK starts / ends editing a value, up / down / the dials change it, back stores it. Since h9 the crop factor and ratio belong to the **Custom Settings bank**, like the grid type itself ([details](#custom-frame-follows-the-custom-settings-bank-h9-i2-j0)).

## Status

- Firmware built from this branch has been **flashed successfully onto a Nikon Z8**.
- The menu-bank changes were used on a camera during development (a link defect found there was fixed).
- The focus shift additions (end point, frame estimate, current focus distance, i-menu start) and the Custom frame grid have been **tested on the camera and work**. They were also checked offline (independent verifier, instruction-level harness, menus in a QEMU emulator).
- **e0 interval timer below 1 s: not tested on a camera.** Checked offline only: verifier, an instruction-level harness of the changed firmware routines, and the Interval page in the emulator (0.0 / 0.1 / 0.2 s steps, OK stores 0.1 s and 0 s, the page reopens on the stored 0.1 s, 01:00'00" still shows the stock form). The emulator cannot run a real interval series (its clock is not set).
- **j0 Name folders by date: not tested on a camera.** Back after its removal in i2, now checked where every file is created (nothing at power-on / off). Checked offline: verifier (7 mutations caught, i2 rejected), `tests/daily_folder_harness` (23 checks), `tests/bank_carry_harness` (24 checks), emulator (bank switch with different folders in banks A / B: option off = bank B's folder, on = the current folder kept; shot trace with a fixed date: date check, name, new-folder step, then the stock file creation; the emulator stops before the file is written). g0..i1 history: [One folder per day (j0)](#one-folder-per-day-j0).
- **h5 Auto ISO dials with live display:** camera-tested as the o2 test build (same code): ISO held + main dial = maximum shown in the ISO field, + sub dial (P / A) = minimum shutter shown in the shutter field, rear screen and viewfinder. Checked offline: verifier, instruction-level harness (49 checks), emulator (see [Auto ISO dials](#auto-iso-dials-with-live-display-h5)).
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
python tests/daily_folder_harness/run.py build/bank/Z_8_0420.bin --qemu /path/to/qemu-system-aarch64  # j0 Name folders by date
python tests/bank_carry_harness/run.py build/bank/Z_8_0420.bin --qemu /path/to/qemu-system-aarch64    # bank carry + folder sync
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

## Auto ISO dials with live display (h5)

Photo mode **with Auto ISO on** only; with Auto ISO off both dials work as stock.

**Hold the ISO button (or any button assigned the ISO function):**
- **Main dial: Auto ISO maximum sensitivity** (Photo shooting menu › ISO sensitivity settings › Auto ISO sensitivity control › Maximum sensitivity), in the steps of the menu (1/3, 1/2 or 1 EV, following the ISO sensitivity step value), clamped at ISO 100 and Hi 2.0. While ISO is held the **ISO field shows the maximum**.
- **Sub dial, in P and A: Auto ISO minimum shutter speed.** The first click switches it from Auto to a manual value; each click is one step of the menu list (1/32000 … 30 s). While ISO is held (and the minimum is manual) the **shutter field shows the minimum in yellow**. In S and M the sub dial switches Auto ISO on / off as stock.
- The ISO setting itself is never changed (no swap); a photo taken while ISO is held uses normal Auto ISO. On release both fields return to the stock readouts.
- Works on the rear monitor and in the viewfinder (live view). Not shown: top control panel, information display without live view, playback.

**Camera test (o2 test build, byte-identical code):** works as described, as fast as the stock ISO display, on the rear screen and in the viewfinder; active only in P and A (user, 2026-12-03).

History: h0 stepped the maximum invisibly; h1–h4 edited it through a swap of the ISO setting during the hold (h2: restore on Auto ISO off; h3: minimum on ISO + sub; h4: minimum removed); o2 (test branch `overlay-test`) introduced the direct maximum and the live display; h5 = o2 merged.

How the display works: the live-view info strip is built from display items (table `0x42AE79A0`); the GUI shooting-state builder `0x404249A0` copies each field's display value into the state block `0xA032CFC50`, and the item drawers turn it into text through the stock text routine `0x4041F150(font class, item, variant, text, colour)`. h5 substitutes the values at the builder's clamps while ISO is held, so the stock compare redraws the fields with the stock fonts:
- shutter: `0x40424D28` (`ldr w8, [x22, #0xc]`, display index 0..84, strings `0x42AFA1A8`) → `ov_state`; drawer colour `0x4041F46C` → `ov_color` (colour 0x3C = yellow);
- ISO: `0x40424D54` (`ldrb w8, [x22, #0x41]`, keys `0x42B04D6C`: 6 = ISO 100, +2 per 1/3 EV … 54 = 25600, 105 … 112 = Hi 0.3 … Hi 2.0) → `ov_iso` (writes +0x41 actual ISO and +0x1AC boxed value).
Condition: held function id `0xA0321EE08` == 5, photo (`0x218C` = 0), Auto ISO on (`0x700060A`); the shutter also needs P / A (`0x2123` = 0x1D / 0x1F) and a manual minimum (`0x200060E` = 1).

Dials: the ISO dial routine `0x40D4654C(main, sub, flag)` first instruction → `ip_dial`: main delta → `mx_dial` (table `0x43A19770` / `0x43A196D0` / `0x43A19858` by ISO step `0x60017F4`, first entry ≥ current, + delta, clamped, set-item `0x300060B`; not in movie, Auto ISO off or the "Recall shooting functions" editing case), sub delta → `ms_dial` (`0x200060E` = 1, `0x2000610` through the 60-entry table `0x42B28508`); a used delta is removed from the stock call. Two 60 / 61-byte maps at payload `0x89FF00` / `0x89FF40` (minimum table index → shutter display index, (maximum − 120) / 4 → ISO key). The hold tracker press / release stores and the old free-dial site are stock.

Checks: the verifier (four entry branches, replayed stock instructions, calls GetDS / set-item only, item ids and set items, stores only to the three display fields, exits, both maps re-derived from the stock tables, hold tracker and free dial stock; six deliberate mutations, including the h4 image, are rejected); `tests/auto_iso_harness` (49 checks under QEMU: maximum steps for the three ISO step tables, clamps, between-entry values, Auto ISO off / movie / recall editing, minimum steps and clamps, P / A / S / M, both dials in one call, ISO keys for ISO 100 … Hi 2.0 and the clamps, shutter indices 1/16000 … 30 s, held / not held / other function / Auto ISO off / movie, colour, preserved registers; the stock image is detected); emulator runs of o2 (maximum 25600 → Hi 0.3 → Hi 0.7 → Hi 0.3 in the ISO field, minimum 1/3200 / 1/2500 in the shutter field, ISO setting never written).

Build:

```sh
python bankmode.py "/path/to/Z_8_0311.bin" --version 04.20 --tag h5 --precapture --lossless-he --stop-budget 3 --pixelshift --output build/bank-photo
python verify_bankmode.py "/path/to/Z_8_0311.bin" build/bank-photo/Z_8_0420.bin --version 04.20 --tag h5 --precapture --lossless-he --stop-budget 3 --pixelshift
python tests/auto_iso_harness/run.py build/bank-photo/Z_8_0420.bin --qemu /path/to/qemu-system-aarch64
```

Expected: `Z_8_0420.bin`, SHA-256 `e371352c57069a964eaea70e14d1f9916792433705d94107ef5b5f825bf705f5` (o2 `d94b104ebd38960c4d51c19f8e34c973460036ab8ddff6ca7138dba35bb0368c`, h4 `005e5e28cf0fc3fe8c138037205134d586e66609599be2f5e0a5be6231a6f24e`, h3 `4db791ce9d7ce8b79aab95097e2f300153056644101552c67e8c2a2cb37c09c8`, h2 `89e55be061082b37f00d958a8a1c4ce4e7b0ba2e6432fca62bc14b2d9605d2db`, h1 `19ca7b4ea681dd8562b3033dc6a9da977ded1ba0e1715e8e734ba4d738a0513d`).

**Other live-view fields drawn through the same text routine** (candidates for the same route): aperture, remaining shots / buffer / card codes, second countdowns, movie / recording time, timecode, focus distance, focal length, "n/m" counters and other numeric counters. Icons are image resources (choice among the item's own images only).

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

## One folder per day (j0)

Photo shooting menu › Storage folder (Rename / Select folder by number / Select folder from list) gets a fourth row, **Name folders by date** (OK toggles ON / OFF). With it on, the first file of a new day goes into the **next free folder number** named `MMMDD` (e.g. `105DEC06`; DCF folder names are three digits 100–999 plus five characters, so the year cannot be included). Later files that day go into the same folder. The switch is **global**: one setting for all banks.

When it runs: at the entry of the stock "create the next file" routine (`0x40866260`), which every new file goes through (stills, video, in-camera copies) and which itself contains Nikon's folder-full step (folder 999 / file 9999, then a folder change). The check runs before that routine takes the storage lock (the stock calls the check makes take the same, recursive lock themselves; none of the five callers holds it), then the stock routine continues unchanged. **Nothing runs at power-on, power-off or in standby**: only creating a file starts it, and the file waits for the check (about 2 ms in the emulator), so even a very fast shot lands in the right folder.

The check: switch on, camera clock set, today's `MMMDD` differs from the folder name setting → if a next folder number exists, set the name (stock set-bytes routine, as *Rename*), refresh the storage code's name cache, then the stock "new folder" step (`0x40869F64(0)`, the interval timer's *New folder*). The step only advances when the current folder holds files, so an empty folder simply takes the new name. At folder 999 nothing changes (stock limit).

Banks: the folder name (`0x2000600`) and folder number (`0x601`) are shooting menu bank settings. With the switch on, the bank copy (`bc_copy`, see below) skips every copy of these two **into the current settings** (bank load, extended stash), so a bank switch keeps the current folder; copies **into** a bank still happen, so every bank you leave holds the current folder and nothing jumps when the switch is turned off again. Switching banks therefore never changes the folder while the option is on.

Limits: *Select folder by number / from list* still work, but the next file of a day whose name differs from the folder name (for example a folder picked from an earlier day) starts today's folder. If the folder name already reads today's `MMMDD` but the current folder was created on another day under a different name (e.g. renamed by hand), the check sees no change. Resetting the shooting menu is not covered (stock behaviour).

History (g0..i2): g0 hooked a release-time check that a normal shot never reaches; h6 hooked the still-capture file wrapper (`0x40F82730`) but was replaced before a camera test because of the concern about changing the folder while a file is written; h7–i1 checked at card mount / clock set / the first shooting-screen tick. On the camera those power-on checks never ran (the camera is never fully off; a power-on does not mount the card again), the rename alone did not move shooting to a new folder, the per-bank folder number made banks drift apart, and one i1 power-on froze (battery pull). i2 removed the feature. j0 brings it back on the file-creation path with the global switch and the bank sync; every g0..i1 site is stock and the verifier checks that (`0x40F97064` / `0x40F9726C` / `0x40FB3D30`, `0x40F82730`, `0x4086405C` / `0x408641D4` / `0x4086AADC`, `0x40CC8610`, `0x408703B4`, `0x40407718`).

## Custom frame follows the Custom Settings bank (h9, i2, j0)

The **Custom frame** crop factor and aspect ratio belong to the **Custom Settings bank**, like the grid type that selects the custom frame. Switching banks (the bank left keeps its values, the new bank's values become current), *Keep stored* / *Auto-store*, linked banks and *Copy* bank carry them. Not covered: **resetting a bank** (the values stay as they were) and **Save / Load menu settings** on the card. A bank that never had a value set starts at 1.00x 3:2.

How: every bank operation copies its list of settings with one stock routine per setting (`0x410161F0`, called only from the copy loop at `0x410135C0`), and that copy only moves the setting's own size, never the spare bytes after it where the custom frame lives (after `0x1AC6`, in the Custom Settings list). The call is replaced by `bc_copy` (code at `0x409FD000`; j0 first skips folder name / number copies into the current settings while Name folders by date is on, see above): the stock copy first, then, for the settings in a small table (`0x409FD200`: `0x1AC6`, 3 bytes), the same spare bytes between the same two slots, with the addresses from the stock slot lookup `0x410157E0`. It runs in the bank switch's own context and only copies memory (no lock, no message, no settings write).

Checks: verifier (site, stock copy first with the caller's arguments, calls, stores, table, nothing else in the area; mutations caught); `tests/bank_carry_harness` (24 checks: carry for `0x1AC6`, `0x120B` and other items stock copy only, failed copies / lookups, an A → B → A switch, j0 folder sync on / off for both items and both directions, preserved registers; the stock image is detected); h9 emulator run with linked banks: custom frame bytes 04 05 03 stored in bank A on A → B, current settings B's default, back on B → A.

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
