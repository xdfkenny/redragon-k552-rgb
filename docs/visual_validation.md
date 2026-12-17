# Visual validation results — OPTICAL CONFIRMATION COMPLETE

- date: 2026-11-18 (GoPro Webcam Dashboard live preview + computer-use screenshots)
- method: set each mode via report 10 (COL06/feature 10), screenshot the live
  GoPro feed showing the keyboard, observe rendered appearance
- config restored after session: yes (`0a 02 01 03 03`)

## Mode appearance table (optically confirmed)

| Mode code | Written | Observed on camera |
|-----------|---------|--------------------|
| 0x01 | brightness 4, speed 3 | soft multi-color pastel gradient across columns (wave-type animation) |
| 0x02 | brightness 4, speed 3 | **dark** — two snapshots 2 s apart, no light (factory default mode; off-type) |
| 0x03 | brightness 4, speed 3 | vivid fixed per-key rainbow distribution |
| 0x04 | brightness 4, speed 0 | **cycling rainbow** (spectrum) |
| 0x05 | brightness 4, speed 3 | soft pastel distribution (breathing family, mid-fade) |
| 0x06 | brightness 4, speed 3 | fixed per-key rainbow (static, default palette) |
| 0x07 | brightness 4, speed 3 | keys dark + sparse purple decaying glows (reactive/ripple family, idle) |
| 0x08 | brightness 4, speed 3 | bright per-key rainbow distribution |
| 0x14 | custom + red stream + brightness 4 | **dark always** — report-11 stream does not modify the saved palette |

## Additional findings

- Config write (report 10) applies ONLY bytes 1–4; bytes 5+ are zeroed by the
  firmware (verified with a distinct marker-byte pattern) — this revision has
  no mode-color field in the config, unlike EVision V2.
- Modes 3/5/6/8 render from a saved per-key palette (the default rainbow);
  report-11 streams and keymap spare bytes do not modify it (both tested with
  read-backs).
- Keymap (report 9) byte0/byte1 are not a live color channel (write persisted,
  no render change; restored afterwards).

## Byte order of report 11 (per-key stream)

Not optically testable — the stream does not render on this firmware revision
(the saved palette lives behind the official checksummed-packet protocol,
which needs output reports; blocked by this HID descriptor on Windows).
Byte order R,G,B stands on upstream evidence (OpenRGB EVision V2 +
SignalRGB EVision plugin, human-validated on real SinoWealth hardware).
