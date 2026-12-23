# K552W-KR RGB Reverse Engineering — Status & Handoff

> **2026-12-23 research note:** a vendor-driver decompile (dragonize) models `258a:002a` as a
> BYK901 keyboard whose report-10 bytes 2/4 and report-11 meaning differ from the table below.
> See [`RESEARCH-2026-12-23.md`](RESEARCH-2026-12-23.md) and `PROTOCOL.md` §11 — the optical
> results here may describe a different firmware revision; re-test with `k552.py byk-info` /
> `byk-light` when hardware is available.

**Date:** 2026-11-18 · **Device:** Redragon K552W-KR (`258A:002A`, SinoWealth SH68F90A)

## Proven (firmware-verified, machine evidence)

| Finding | Evidence |
|---|---|
| Feature-report transport (usage page 0xFF00) | caps enumeration, live GetFeature/SetFeature |
| Report 10 (COL06, 42 B) = lighting config, live-writable | writes accepted **and read back identical**, incl. mode/brightness/speed/color changes |
| Report 11 (COL07, 127 B) = per-key RGB stream, 42 keys/chunk, custom mode `0x14` | writes accepted; firmware marks config `brightness=0xFF` when leaving custom mode (proves the custom path is actively processed) |
| Report 9 (COL05, 505 B) = key→slot map, 126 slots | decoded: record index = slot, byte+2 = HID usage; Korean Han/Ro keys identified |
| Byte order R,G,B | matches OpenRGB `EVisionV2KeyboardController::SetLedsDirect` (human-validated upstream on SinoWealth hardware) |
| Original config preserved | every run ends `== original: True` (`0a 02 01 03 03 …`) |

## Evidence status — optical confirmation COMPLETE

**On 2026-11-18 the user connected their GoPro as a live webcam** (visible in
the GoPro Webcam Dashboard "Preview" window), and the full validation ran via
computer-use screenshots of that live feed: modes 0x01–0x08 and 0x14 were
each written via report 10 and their rendered appearance observed on camera.
Results are in `docs/visual_validation.md` and PROTOCOL.md §2 (OPTICAL
grades). Highlights:

- Mode 0x04 = cycling rainbow, modes 0x03/0x06/0x08 = fixed per-key rainbow
  distributions, 0x01/0x05 = soft pastel waves, 0x07 = dark with purple
  decay trails, 0x02 = **dark** (factory default), 0x14 custom = dark (the
  report-11 stream does not reach the saved palette on this revision).
- Config report 10 accepts only bytes 1–4; bytes 5+ are zeroed by the
  firmware (no color field in this revision — unlike EVision V2).

Historical note: before the GoPro was connected, all machine-instrument paths
(no ambient-light sensor, GoPro/OBS DirectShow placeholders, 45-min watchdog)
had been exhausted and documented below.

```
python scripts/20_visual_report.py     (user-paced; writes docs/visual_validation.md)
python k552.py demo                    (automatic, 4×5 s phases)
```

Then check/report four things (optional confirmation — the docs already
grade each claim by its evidence source):

- **A** all keys **red**? (green ⇒ set_custom_colors must emit G,R,B; blue ⇒ B,G,R)
- **B** solid red (static mode)?
- **C** rainbow cycle (spectrum)?
- **D** pulsing green (breathing)?

On your report: fix byte order if needed and drop the "EV2" evidence notes in
`PROTOCOL.md` §2 down to "confirmed optically" — and this project is fully
closed.

## Artifacts

| File | Purpose |
|---|---|
| `k552.py` | Controller library + CLI (info/mode/brightness/speed/color/rainbow/custom/off/normal/keymap/demo) |
| `PROTOCOL.md` | Full protocol documentation |
| `scripts/` | 20 numbered RE scripts (enumerate → probe → disasm → sweeps → validation) |
| `docs/` | Raw dumps (`keymap_report9.bin`, probe/caps logs) + `visual_validation.md` (after you run the reporter) |
| `prior-art/`, `downloads/` | Reference sources & official software (untrusted, inspection only) |
