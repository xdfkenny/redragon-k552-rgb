# Redragon K552 (K552W-KR) RGB Protocol & Controller

Reverse-engineered USB HID RGB protocol, Python CLI (`k552.py`), Electron desktop controller (`app/`), and hardware validation notes for the **Redragon K552 / K552W-KR Kumara RGB** (`VID 0x258A`, `PID 0x002A`, SinoWealth `SH68F90A` / `BYK916`).

## Contents

- [`PROTOCOL.md`](PROTOCOL.md) — Full HID topology, report formats (COL05 keymap, COL06 lighting config, COL07 per-key RGB stream), and firmware notes verified live on hardware.
- [`VALIDATION.md`](VALIDATION.md) — Optical/hardware validation summary.
- [`k552.py`](k552.py) — Standalone Windows Python CLI for reading/writing lighting effects, brightness, speed, direction, colors, and keymaps.
- [`app/`](app/) — Electron + `koffi` desktop GUI (no native C++ compiler required).
- [`scripts/`](scripts/) — Reverse-engineering probe & analysis scripts.

## Quick Start

### Python CLI (Windows)

```bash
pip install pywinusb
python k552.py info
python k552.py mode 6
python k552.py color ff00aa
python k552.py brightness 4
```

### Desktop App (Windows)

```bash
cd app
npm install
npm start
```

## Tests

```bash
python -m unittest discover -s tests -v
```
