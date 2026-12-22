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
collections straight from the registry (no chooser dialogs). On Windows
without the keyboard plugged in, or on macOS/Linux (where `hid.dll` does not
exist), the app stays usable and drops into **simulation mode**: a chip in the
header says `Simulation`, the preview is watermarked `simulated device`, and
all controls operate on an in-memory K552. Opening `index.html` directly in a
browser gives the same simulated UI (no Electron needed).

## What works

| Control | How |
|---|---|
| 8 onboard lighting effects + custom | mode buttons → config report 10 (COL06) — appearances optically verified |
| Brightness 0–4, Speed 0–5, Direction 0–3 | sliders → same config report |
| Presets | one-tap chips (Cryo wave, Rainbow cycle, Soft breathe, Vivid fixed, Reactive, Rainbow bright, Stealth) |
| Live preview | animated TKL keyboard approximating the optical table in `PROTOCOL.md`; pause/resume; honours reduced motion |
| Off / Factory default / Read current | quick actions |
| Keymap (slot table) | read from report 9 (COL05), auto-refreshes layout slots |
| Per-key painter | click keys (auto-enters custom 0x14), fill/clear, stream 3 × 42-key chunks to report 11 (COL07); palette + brush persist in localStorage — **see caveat** |

## Known firmware limitation

This K552 revision **stores** streamed per-key palettes but renders only the
*saved* palette (which ships as a rainbow and is written by the vendor tool
through a different, protected protocol path — output reports, blocked by
this HID descriptor on Windows). The painter is kept in the UI because the
storage path works and future revisions / a Linux hidraw host can render it.
Details: `../PROTOCOL.md` §3/§8.

## Architecture

- `main.js` — Electron main; IPC endpoints wrapping the HID layer (lazy `require("./hid")` so the window still opens on macOS/Linux and reports a clean error)
- `hid.js` — koffi (FFI) calls into `hid.dll` + registry-based device
  enumeration; keeps **all** handles per collection (the registry holds ~9
  stale port instances per collection; stale handles fail and are skipped,
  the live one answers)
- `protocol.js` — UMD protocol/model shared by the renderer and Node tests:
  layout, modes, presets, config/RGB/keymap math, `createSimDevice()`
- `preload.js` — contextBridge API surface
- `renderer.js` — UI logic, real-vs-simulated backend, preview animation, painter
- `index.html` / `styles.css` — dark "lighting rig" shell: stage, presets, effects, painter

Tests: `node --test ../tests/protocol.test.js` (protocol + simulated device).

The simulated device also covers the failure path: if `window.api.connect()` fails
(no keyboard, wrong platform, macOS/Linux), the renderer switches to simulation and
keeps the reason visible in the status bar (e.g. `keyboard not reachable (HID backend
unavailable on darwin) · simulated K552`). `prefers-reduced-motion` pauses the
preview animation automatically.

Verification: every control was exercised end-to-end (UI click → HID write →
LED render) and observed through the user's GoPro webcam feed.
