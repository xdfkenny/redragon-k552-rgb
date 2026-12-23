# redragon-k552-rgb

<p align="center">
  <a href="https://github.com/xdfkenny/redragon-k552-rgb/actions/workflows/ci.yml"><img src="https://github.com/xdfkenny/redragon-k552-rgb/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/Python-3.10+-3776AB.svg" alt="Python 3.10+" /></a>
  <a href="https://www.electronjs.org/"><img src="https://img.shields.io/badge/Electron-33-47848F.svg" alt="Electron 33" /></a>
  <a href="https://koffi.dev/"><img src="https://img.shields.io/badge/HID-Windows%20FFI%20(koffi)-0078D6.svg" alt="Windows HID FFI" /></a>
</p>

> Reverse-engineered USB HID RGB protocol, Python CLI, and Electron desktop controller for the Redragon K552 / K552W-KR Kumara RGB keyboard.

**redragon-k552-rgb** documents and implements the vendor HID feature-report protocol for the **Redragon K552W-KR** (`VID 0x258A`, `PID 0x002A`, SinoWealth `SH68F90A` / `BYK916`). Every report layout, mode ID, and parameter bound was recovered by live probing + static analysis of the vendor `HidServ.dll` and optically verified on physical hardware.

---

## Features

- **Documented HID protocol** — complete specification of interface 1 (`usage page 0xFF00`) collections: `COL05` (505-byte key→LED slot map), `COL06` (42-byte live lighting config), and `COL07` (127-byte per-key RGB stream, 42 keys/chunk).
- **Standalone Python CLI (`k552.py`)** — read/write lighting modes (`wave`, `wave2`, `wheel`, `spectrum`, `breathing`, `static`, `reactive`, `ripple`, `custom`), brightness (`0–4`), speed (`0–5`), direction (`0–3`), RGB color, keymap dumps, and an automated restore-safe demo.
- **Zero-compiler Electron GUI (`app/`)** — uses `koffi` FFI straight into `hid.dll` and `kernel32.dll` (no node-gyp or C++ toolchain required), enumerates HID instances from the Windows registry, and renders an interactive keyboard from the live `COL05` slot map.
- **Simulation mode + live preview** — open `app/index.html` (or run the Electron app on macOS/Linux) and the same UI runs against an in-memory simulated K552: 7 presets, animated preview approximating the optically verified effects, per-key painter, and full config reads/writes. No keyboard required; the HID layer stays untouched until **Connect keyboard** succeeds.
- **Shared protocol module (`app/protocol.js`)** — config clamping, RGB chunking, keymap encoding/decoding and the simulated device are one UMD file used by the renderer and Node tests.
- **Cross-platform protocol helpers** — packet builders, clamping, RGB chunk packing, and keymap decoding in `k552.py` are pure Python with lazy Windows HID loading so tests run on Linux CI as well as Windows.
- **Reproducible RE scripts** — full numbered probe, descriptor dump, disassembly, and validation pipeline under `scripts/` and `wsl/`.

---

## Architecture

```mermaid
graph LR
  CLI[k552.py · Python CLI] -->|ctypes hid.dll| WINHID[Windows HID Interface 1 · 0xFF00]
  UI[app/renderer.js · Electron UI] -->|IPC preload| MAIN[app/main.js + app/hid.js · koffi FFI]
  MAIN -->|hid.dll / kernel32.dll| WINHID
  WINHID -->|Report 9 · 505 B| COL05[COL05 · Key-to-LED Slot Map]
  WINHID -->|Report 10 · 42 B| COL06[COL06 · Live Lighting Config]
  WINHID -->|Report 11 · 127 B x3| COL07[COL07 · Per-Key RGB Stream]
```

| Collection | Report ID | Length | Access | Purpose |
|---|---|---|---|---|
| `COL05` | `9` | 505 B | read | 126-slot key → LED table (4 bytes/record) |
| `COL06` | `10` | 42 B | read / write | Live effect mode, brightness, speed, direction, RGB color |
| `COL07` | `11` | 127 B | write-only | Per-key RGB stream (3 chunks × 42 keys) |

---

## Repository layout

```text
k552.py                 Python CLI + pure protocol builders/parsers (Windows HID backend)
app/
  main.js               Electron main process and IPC bridge (closes HID handles on quit; degrades cleanly without hid.dll)
  protocol.js           shared UMD protocol + layout + presets + simulated device (renderer + Node tests)
  hid.js                koffi FFI wrapper for hid.dll + registry-based HID enumeration
  preload.js            contextBridge API surface
  renderer.js           interactive keyboard UI built from live COL05 slot map
  index.html / styles.css
  README.md             desktop app notes
scripts/                numbered RE scripts (01_enumerate.py .. 22_camera_watchdog.py)
wsl/                    Linux / WSL hidraw EVision V2 probe scripts
docs/                   captured descriptors, probe logs, write sites, visual validation notes
tests/
  test_k552.py          unit tests for config clamping, RGB chunking, keymap parsing, presets, simulator
  protocol.test.js      Node tests for app/protocol.js (shared by renderer + simulator)
PROTOCOL.md             full reverse-engineered protocol specification
VALIDATION.md           hardware and optical validation summary
```

---

## Getting started

### Prerequisites

| Tool | Version | Used for |
|---|---|---|
| Windows 10/11 | x64 | live USB HID access (`hid.dll`) |
| Python | 3.10+ | `k552.py` CLI (`pip install pywinusb`) and unit tests |
| Node.js | 22+ | Electron desktop app (`app/`) |

### Python CLI

```bash
git clone https://github.com/xdfkenny/redragon-k552-rgb.git && cd redragon-k552-rgb
pip install pywinusb

python k552.py info                 # read current lighting config
python k552.py mode 6               # static mode
python k552.py color ff00aa         # hex RGB color
python k552.py brightness 4         # 0..4
python k552.py rainbow              # spectrum cycle
python k552.py keymap               # dump live key->LED slot table
python k552.py presets              # list built-in presets (cryo, cycle, breathe, vivid, reactive, bright, stealth)
python k552.py preset cycle         # apply a named preset

# No keyboard / not on Windows — run any command against an in-memory device:
python k552.py --sim info
python k552.py --sim preset cryo
```

### Desktop app

```bash
cd app
npm install
npm start
```

Click **Connect keyboard** to open the live HID collections directly without a device chooser dialog. If no K552 is found (or on macOS/Linux, where `hid.dll` is unavailable) the app automatically falls back to its **simulation mode**: chip shows `Simulation`, a watermark marks the keyboard as simulated, and every control still works against the in-memory device — including the observed firmware quirks. You can also just open `app/index.html` in a browser for the same preview without Electron.

---

## Development

| Area | Command |
|---|---|
| Python protocol + CLI tests | `python -m unittest discover -s tests -v` |
| Python syntax check | `python -m py_compile k552.py` |
| JS protocol + simulator tests | `node --test tests/protocol.test.js` |
| Electron JS syntax check | `node --check app/main.js && node --check app/hid.js && node --check app/preload.js && node --check app/protocol.js && node --check app/renderer.js` |

---

## Research (2026-12-23)

While the keyboard was away, newer public work was reviewed — see [`RESEARCH-2026-12-23.md`](RESEARCH-2026-12-23.md)
and [`PROTOCOL.md`](PROTOCOL.md) §11:

- **dragonize** (vendor-driver decompile) models `258a:002a` as a **BYK901** keyboard with a
  different report-10 field map and a 127-byte **report-11 group mask** for custom
  ("Gaming Special Key") per-key groups — a testable hypothesis, not yet confirmed on our unit.
- **SMK firmware v2** (`Scrollog/redragon-k552-smk-firmware`, upstream `carlossless/smk`) now
  documents the K552 ABNT2 with per-key RGB, layers and macros — our K552W-KR is a different
  layout, so a port would need its own layout and a verified backup first.

Test commands added (work offline with `--sim`; read-only info first, always restore with `writecfg`):

```bash
python k552.py byk-info
python k552.py byk-light --mode 4 --group 9 --speed 3 --brightness 4
python k552.py byk-game 9 esc w a s d
python k552.py writecfg <42-byte hex>
```

---

## Known limitations

> [!NOTE]
> This K552W-KR firmware revision **stores** streamed per-key palettes sent to `COL07` (report 11), but renders only its *saved* onboard palette (written by the vendor tool over output reports blocked by this HID descriptor on Windows). All 8 onboard effects, brightness, speed, direction, mode colors, and keymap reads work live; see [`PROTOCOL.md`](PROTOCOL.md) §3/§8 for full details.

- Vendor firmware binaries, stock dumps (`*.hex`, `*.bin`), and webcam frames are intentionally excluded from source control via `.gitignore`.

---

## Documentation

- [`PROTOCOL.md`](PROTOCOL.md) — HID topology, byte-level report layouts, and firmware notes.
- [`RESEARCH-2026-12-23.md`](RESEARCH-2026-12-23.md) — BYK901 driver model, SMK v2, and other family prior art.
- [`VALIDATION.md`](VALIDATION.md) — optical verification log.
- [`app/README.md`](app/README.md) — Electron controller architecture.

---

<p align="center">
  <sub>redragon-k552-rgb · Hardware-verified HID RGB protocol and controller for the Redragon K552.</sub>
</p>
