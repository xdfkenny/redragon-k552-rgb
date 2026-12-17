# K552 Control (reverse engineered)

Desktop controller for the **Redragon K552 / K552W-KR RGB keyboard**
(USB `VID 258A PID 002A`, SinoWealth SH68F90A), built on the protocol
reverse engineered in `../PROTOCOL.md`.

## Run

```
npm install        # once (Electron + koffi, no compilers needed)
npm start
```

Then click **Connect keyboard** — the app enumerates the keyboard's HID
collections straight from the registry (no chooser dialogs).

## What works

| Control | How |
|---|---|
| 8 onboard lighting effects | mode buttons → config report 10 (COL06) — appearances optically verified |
| Brightness 0–4, Speed 0–5, Direction 0–3 | sliders → same config report |
| Off / Factory default / Read current | quick actions |
| Keymap (slot table) | read from report 9 (COL05), auto-refreshes layout slots |
| Per-key painter | streams to report 11 (COL07) — **see caveat** |

## Known firmware limitation

This K552 revision **stores** streamed per-key palettes but renders only the
*saved* palette (which ships as a rainbow and is written by the vendor tool
through a different, protected protocol path — output reports, blocked by
this HID descriptor on Windows). The painter is kept in the UI because the
storage path works and future revisions / a Linux hidraw host can render it.
Details: `../PROTOCOL.md` §3/§8.

## Architecture

- `main.js` — Electron main; IPC endpoints wrapping the HID layer
- `hid.js` — koffi (FFI) calls into `hid.dll` + registry-based device
  enumeration; keeps **all** handles per collection (the registry holds ~9
  stale port instances per collection; stale handles fail and are skipped,
  the live one answers)
- `preload.js` — contextBridge API surface
- `renderer.js` — UI logic, visual keyboard built from the live slot map

Verification: every control was exercised end-to-end (UI click → HID write →
LED render) and observed through the user's GoPro webcam feed.
