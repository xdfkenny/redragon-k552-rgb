"""k552.py - Reverse-engineered RGB controller for the Redragon K552 (K552W-KR).

Protocol recovered by live probing + static analysis of the official
"K552 Control" software (HidServ.dll) + prior art (OpenRGB EVision V2,
SignalRGB plugins). See PROTOCOL.md for the full write-up.

Device:   USB VID 0x258A (SinoWealth/BYK916 = SH68F90A) PID 0x002A
Transport: HID feature reports on interface 1 (usage page 0xFF00)
  - COL06 / report id 10, 42 bytes : lighting config (read+write, live)
  - COL07 / report id 11, 127 bytes: per-key RGB stream, 42 keys/write (write-only)
  - COL05 / report id 9, 505 bytes : key->slot map (read-only)

CLI:
  python k552.py info                 read current config
  python k552.py mode 6               set effect mode (see MODES)
  python k552.py brightness 3         0..4
  python k552.py speed 2              0=fastest .. 5=slowest
  python k552.py color ff0000         set mode color (hex RGB)
  python k552.py rainbow              quick demo: spectrum mode
  python k552.py custom red           per-key custom: 3 bands red/green/blue
  python k552.py custom solid ff00ff  per-key custom: single color
  python k552.py off                  static mode, brightness 0, black
  python k552.py keymap               dump the key->slot map
"""
import ctypes
import sys
import time

try:
    from ctypes import wintypes
except ImportError:  # pragma: no cover - non-Windows
    wintypes = None

_hid = None
_kernel32 = None
_pyhid = None


def _load_win_hid():
    global _hid, _kernel32, _pyhid
    if _hid is not None:
        return _hid, _kernel32, _pyhid
    if sys.platform != "win32":
        raise RuntimeError("Windows HID backend requires win32")
    import pywinusb.hid as pyhid

    h = ctypes.WinDLL("hid")
    k = ctypes.WinDLL("kernel32")
    h.HidD_GetFeature.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.ULONG]
    h.HidD_SetFeature.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.ULONG]
    _hid, _kernel32, _pyhid = h, k, pyhid
    return _hid, _kernel32, _pyhid

VID, PID = 0x258A, 0x002A
INVALID_HANDLE = -1

CFG_REPORT, CFG_LEN = 10, 42
KEY_RGB_REPORT, KEY_RGB_LEN, KEYS_PER_WRITE = 11, 127, 42
KEYMAP_REPORT, KEYMAP_LEN = 9, 505
TOTAL_SLOTS = 126

MODES = {
    "wave": 0x01, "wave2": 0x02, "wheel": 0x03, "spectrum": 0x04,
    "breathing": 0x05, "static": 0x06, "reactive": 0x07, "ripple": 0x08,
    "custom": 0x14,
}

KBD_NAMES = {
    0x01: "LCtrl*", 0x02: "LShift*",
    0x04: "A", 0x05: "B", 0x06: "C", 0x07: "D", 0x08: "E", 0x09: "F",
    0x0a: "G", 0x0b: "H", 0x0c: "I", 0x0d: "J", 0x0e: "K", 0x0f: "L",
    0x10: "M", 0x11: "N", 0x12: "O", 0x13: "P", 0x14: "Q", 0x15: "R",
    0x16: "S", 0x17: "T", 0x18: "U", 0x19: "V", 0x1a: "W", 0x1b: "X",
    0x1c: "Y", 0x1d: "Z", 0x1e: "1", 0x1f: "2", 0x20: "3", 0x21: "4",
    0x22: "5", 0x23: "6", 0x24: "7", 0x25: "8", 0x26: "9", 0x27: "0",
    0x28: "Enter", 0x29: "Esc", 0x2a: "BS", 0x2b: "Tab", 0x2c: "Space",
    0x2d: "-", 0x2e: "=", 0x2f: "[", 0x30: "]", 0x31: "\\",
    0x32: "NonUS#", 0x33: ";", 0x34: "'", 0x35: "`", 0x36: ",", 0x37: ".",
    0x38: "/", 0x39: "Caps", 0x3a: "F1", 0x3b: "F2", 0x3c: "F3",
    0x3d: "F4", 0x3e: "F5", 0x3f: "F6", 0x40: "F7", 0x41: "F8",
    0x42: "F9", 0x43: "F10", 0x44: "F11", 0x45: "F12", 0x46: "PrtSc",
    0x47: "SLock", 0x48: "Pause", 0x49: "Ins", 0x4a: "Home", 0x4b: "PgUp",
    0x4c: "Del", 0x4d: "End", 0x4e: "PgDn", 0x4f: "Right", 0x50: "Left",
    0x51: "Down", 0x52: "Up", 0x64: "ISO-\\", 0x65: "Menu",
    0x87: "Han/Ro?", 0xb0: "Han/Conv?",
}


def apply_effect_to_config(
    cfg_bytes,
    *,
    mode=None,
    brightness=None,
    speed=None,
    direction=None,
    color=None,
    random_color=None,
):
    """Return a modified 42-byte COL06 lighting config buffer."""
    cfg = bytearray(cfg_bytes)
    if len(cfg) < CFG_LEN:
        cfg.extend(b"\x00" * (CFG_LEN - len(cfg)))
    if mode is not None:
        cfg[1] = mode & 0xFF
    if brightness is not None:
        cfg[2] = max(0, min(4, brightness))
    if speed is not None:
        cfg[3] = max(0, min(5, speed))
    if direction is not None:
        cfg[4] = max(0, min(3, direction))
    if random_color is not None:
        cfg[5] = 1 if random_color else 0
        cfg[6], cfg[7], cfg[8] = 0, 0, 0
    elif color is not None:
        cfg[5], cfg[6], cfg[7] = (max(0, min(255, c)) for c in color)
    return bytes(cfg[:CFG_LEN])


def build_rgb_chunks(slots):
    """Pack up to TOTAL_SLOTS (r, g, b) tuples into 3 x 126-byte COL07 payloads."""
    padded = list(slots[:TOTAL_SLOTS])
    while len(padded) < TOTAL_SLOTS:
        padded.append((0, 0, 0))
    chunks = []
    for chunk in range(3):
        data = bytearray()
        for i in range(chunk * KEYS_PER_WRITE, (chunk + 1) * KEYS_PER_WRITE):
            r, g, b = padded[i]
            data.extend((r & 0xFF, g & 0xFF, b & 0xFF))
        chunks.append(bytes(data))
    return chunks


def parse_keymap_report(raw):
    """Parse a 505-byte COL05 report into 126 (usage, aux) tuples."""
    if len(raw) < KEYMAP_LEN:
        raise ValueError(f"keymap report too short: {len(raw)} < {KEYMAP_LEN}")
    table = []
    for k in range(TOTAL_SLOTS):
        rec = raw[1 + 4 * k:1 + 4 * k + 4]
        table.append((rec[2], rec[1]))
    return table


class K552:
    def __init__(self):
        self._hid, self._kernel32, self._pyhid = _load_win_hid()
        self.h_cfg = self.h_rgb = self.h_map = None
        self._open()

    def _open(self):
        for d in self._pyhid.find_all_hid_devices():
            if d.vendor_id != VID or d.product_id != PID:
                continue
            p = d.device_path.lower()
            tag = "&col06" in p, "&col07" in p, "&col05" in p
            h = self._kernel32.CreateFileW(d.device_path, 0xC0000000 | 0x40000000, 3, None, 3, 0, None)
            if h in (INVALID_HANDLE, 0xFFFFFFFFFFFFFFFF):
                continue
            if tag[0]:
                self.h_cfg = h
            elif tag[1]:
                self.h_rgb = h
            elif tag[2]:
                self.h_map = h
        if not self.h_cfg:
            raise RuntimeError("K552 (258A:002A) COL06 not found - is the keyboard plugged in?")

    def close(self):
        for h in (self.h_cfg, self.h_rgb, self.h_map):
            if h not in (None, INVALID_HANDLE):
                self._kernel32.CloseHandle(h)

    # ---- low level ----
    def _get(self, h, rid, ln):
        buf = ctypes.create_string_buffer(ln)
        buf[0] = bytes([rid])
        return buf.raw[:ln] if self._hid.HidD_GetFeature(h, buf, ln) else None

    def _set(self, h, rid, payload, ln):
        payload = bytes(payload)
        if payload and payload[0] == rid:
            payload = payload[1:]  # caller passed a full read-back packet
        pkt = bytes([rid]) + payload
        buf = ctypes.create_string_buffer(pkt, ln)
        return bool(self._hid.HidD_SetFeature(h, buf, ln))

    # ---- config (COL06 / report 10) ----
    def read_config(self):
        return self._get(self.h_cfg, CFG_REPORT, CFG_LEN)

    def write_config(self, cfg):
        return self._set(self.h_cfg, CFG_REPORT, cfg, CFG_LEN)

    def get_mode(self):
        return self.read_config()[1]

    def set_effect(self, mode=None, brightness=None, speed=None, direction=None,
                   color=None, random_color=None):
        cfg = apply_effect_to_config(
            self.read_config(),
            mode=mode,
            brightness=brightness,
            speed=speed,
            direction=direction,
            color=color,
            random_color=random_color,
        )
        return self.write_config(cfg)

    # ---- per-key custom mode (COL07 / report 11) ----
    def set_custom_colors(self, slots):
        """slots: list of (r,g,b) tuples for slot indices 0..TOTAL_SLOTS-1.
        Streams 3 chunks of 42 keys. Enables custom mode first."""
        self.set_effect(MODES["custom"])
        time.sleep(0.05)
        ok = True
        for data in build_rgb_chunks(slots):
            ok &= self._set(self.h_rgb, KEY_RGB_REPORT, data, KEY_RGB_LEN)
            time.sleep(0.02)
        return ok

    def custom_solid(self, rgb):
        self.set_custom_colors([rgb] * TOTAL_SLOTS)

    # ---- keymap (COL05 / report 9) ----
    def read_keymap(self):
        return self._get(self.h_map, KEYMAP_REPORT, KEYMAP_LEN)

    def keymap_table(self):
        return parse_keymap_report(self.read_keymap())


def hex_rgb(s):
    s = s.strip().lstrip("#")
    if len(s) != 6:
        raise ValueError(f"expected 6-digit hex RGB, got {s!r}")
    return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return
    kb = K552()
    try:
        cmd = args[0]
        if cmd == "info":
            cfg = kb.read_config()
            mode = cfg[1]
            name = next((k for k, v in MODES.items() if v == mode), f"0x{mode:02X}")
            print(f"config   : {cfg.hex(' ')}")
            print(f"mode     : {mode:#04x} ({name})")
            print(f"brightness: {cfg[2]} (0-4)")
            print(f"speed    : {cfg[3]} (0=fastest..5=slowest)")
            print(f"direction: {cfg[4]}")
            print(f"aux[5..8]: {cfg[5:9].hex(' ')}")
        elif cmd == "mode":
            kb.set_effect(int(args[1], 0))
            print("ok")
        elif cmd in ("brightness", "speed", "direction"):
            cfg = bytearray(kb.read_config())
            cfg[{"brightness": 2, "speed": 3, "direction": 4}[cmd]] = int(args[1], 0)
            kb.write_config(cfg)
            print("ok")
        elif cmd == "color":
            r, g, b = hex_rgb(args[1])
            kb.set_effect(color=(r, g, b))
            print("ok")
        elif cmd == "rainbow":
            kb.set_effect(MODES["spectrum"])
            print("ok - spectrum cycle")
        elif cmd == "off":
            kb.set_effect(MODES["static"], brightness=0, color=(0, 0, 0))
            print("ok - static black")
        elif cmd == "custom":
            if len(args) > 2 and args[1] == "solid":
                kb.custom_solid(hex_rgb(args[2]))
            elif args[1] == "bands":
                kb.set_custom_colors([(255, 0, 0)] * 42 + [(0, 255, 0)] * 42 + [(0, 0, 255)] * 42)
            else:
                kb.custom_solid(hex_rgb(args[1]) if len(args) > 1 else (255, 0, 0))
            print("ok - custom mode")
        elif cmd == "normal":
            kb.set_effect(MODES["wave2"])
            print("ok - back to onboard wave effect")
        elif cmd == "keymap":
            for k, (usage, aux) in enumerate(kb.keymap_table()):
                name = KBD_NAMES.get(usage, f"?{usage:02X}") if usage else "-"
                if name != "-":
                    print(f"slot {k:3d}: {name:10s} (usage 0x{usage:02X}, aux 0x{aux:02X})")
        elif cmd == "demo":
            # Labeled validation phases, 5 s each — watch the keyboard:
            # A custom solid red -> B static red -> C spectrum -> D breathing green
            orig = kb.read_config()
            print("original:", orig.hex(" "))
            try:
                phases = [
                    ("A: ALL keys solid RED  (custom per-key + RGB order test)",
                     lambda: kb.custom_solid((255, 0, 0))),
                    ("B: solid RED           (static mode + color bytes)",
                     lambda: kb.set_effect(MODES["static"], color=(255, 0, 0))),
                    ("C: rainbow animation   (spectrum mode)",
                     lambda: kb.set_effect(MODES["spectrum"])),
                    ("D: pulsing GREEN       (breathing mode)",
                     lambda: kb.set_effect(MODES["breathing"], color=(0, 255, 0))),
                ]
                for label, fn in phases:
                    print(f"\n>>> LOOK NOW ({time.strftime('%H:%M:%S')}): {label}")
                    fn()
                    time.sleep(5)
            finally:
                kb.write_config(orig)
                time.sleep(0.8)
                final = kb.read_config()
                if final[2] == 0xFF:  # leaving custom mode can set brightness 0xFF
                    cfg = bytearray(final)
                    cfg[2] = orig[2]
                    kb.write_config(cfg)
                    time.sleep(0.5)
                    final = kb.read_config()
                print("\nrestored:", final.hex(" "), "== original:", final == orig)
        else:
            print(f"unknown command {cmd!r}")
    finally:
        kb.close()


if __name__ == "__main__":
    main()
