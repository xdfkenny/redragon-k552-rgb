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
  python k552.py presets              list built-in presets
  python k552.py preset cycle         apply a named preset (cryo, cycle, breathe, ...)

Offline / no keyboard at hand:
  python k552.py --sim info           run any command against an in-memory simulated device
  python k552.py --sim preset cryo    works on macOS/Linux/CI without HID or the keyboard

Vendor-driver (BYK901) research commands — experimental, read RESEARCH-2026-12-23.md first:
  python k552.py byk-info             decode report 10 with the BYK901 field map next to the legacy one
  python k552.py byk-light --mode 4 --group 9 --speed 3 --brightness 4
  python k552.py byk-game 9 esc w a s d   set mode 4/group 9 + report 11 per-key group mask
  python k552.py writecfg <42-byte-hex>   restore a saved config buffer exactly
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

# One-tap presets shared with the Electron app (app/protocol.js PRESETS).
# Only optically verified modes from PROTOCOL.md + in-range parameters.
PRESETS = {
    "cryo":     {"label": "Cryo wave",      "mode": 0x01, "brightness": 3, "speed": 2, "direction": 0},
    "cycle":    {"label": "Rainbow cycle",  "mode": 0x04, "brightness": 4, "speed": 1, "direction": 0},
    "breathe":  {"label": "Soft breathe",   "mode": 0x05, "brightness": 2, "speed": 2, "direction": 0},
    "vivid":    {"label": "Vivid fixed",    "mode": 0x03, "brightness": 3, "speed": 2, "direction": 0},
    "reactive": {"label": "Reactive",       "mode": 0x07, "brightness": 4, "speed": 2, "direction": 0},
    "bright":   {"label": "Rainbow bright", "mode": 0x08, "brightness": 4, "speed": 2, "direction": 0},
    "stealth":  {"label": "Stealth / off",  "mode": 0x02, "brightness": 0, "speed": 3, "direction": 3},
}


def mode_name(code):
    """Human name for a mode byte (first matching entry in MODES)."""
    return next((k for k, v in MODES.items() if v == code), f"0x{code:02X}")


def preset_effect(name):
    """Return set_effect() keyword arguments for a named preset."""
    if name not in PRESETS:
        raise ValueError(f"unknown preset {name!r} (choose from {', '.join(PRESETS)})")
    p = PRESETS[name]
    return {
        "mode": p["mode"],
        "brightness": p["brightness"],
        "speed": p["speed"],
        "direction": p["direction"],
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


# ---------------------------------------------------------------------------
# BYK901 / SinoWealth OemDrv field map (dragonize driver decompile, 2026-12).
# NOT verified on this unit yet — kept separate from the legacy EV2-style map
# used by `info`, `mode`, `brightness`, ... See RESEARCH-2026-12-23.md.
#   report 10 (42 B): [1] mode hw (1..9), [2] colour group (1..15),
#                     [3] speed raw (1..5), [4] brightness raw (0..5)
#   report 11 (127 B): [0]=0x0B, [1]=group (1..15), [2+m]=7 if matrix slot m
#                     is lit in the custom ('Gaming Special Key') group, else 0
#   report 12 (1921 B): macro area (0x780 bytes; 0xc0-byte records, 3 B/event)
# ---------------------------------------------------------------------------
BYK_MODES = {
    1: "Steady", 2: "Shadow disappear", 3: "Breathing",
    4: "Gaming Special Key", 5: "Marquee effect", 6: "Diagonal transformation",
    7: "Retro snake", 8: "Flowing light and color", 9: "Stars",
}
BYK_CUSTOM_MODE = 4
BYK_GROUP_COUNT = 15
BYK_CUSTOM_GROUPS = (9, 10, 11, 12, 13, 14, 15)  # paint_groups 0x7f00 (wire group = idx+1)
BYK_MATRIX = 0x7E
BYK_DEFAULT_CUSTOM_KEYS = (0x29, 0x1A, 0x04, 0x16, 0x07, 0x52, 0x50, 0x51, 0x4F)  # Esc, W, A, S, D, arrows


def parse_byk_config(cfg_bytes):
    """Decode a 42-byte report-10 config with the BYK901 field map."""
    cfg = bytes(cfg_bytes[:CFG_LEN])
    if len(cfg) < CFG_LEN:
        cfg += bytes(CFG_LEN - len(cfg))
    mode = cfg[1]
    return {
        "mode": mode,
        "mode_name": BYK_MODES.get(mode, f"0x{mode:02X}"),
        "group": cfg[2],
        "speed": cfg[3],
        "brightness": cfg[4],
        "custom": mode == BYK_CUSTOM_MODE,
        "extra": cfg[5:CFG_LEN],
    }


def apply_byk_effect(cfg_bytes, *, mode=None, group=None, speed=None, brightness=None):
    """Return a 42-byte config with BYK901 fields applied (clamped)."""
    cfg = bytearray(cfg_bytes[:CFG_LEN])
    if len(cfg) < CFG_LEN:
        cfg.extend(bytes(CFG_LEN - len(cfg)))
    if mode is not None:
        cfg[1] = int(mode) & 0xFF
    if group is not None:
        cfg[2] = max(1, min(BYK_GROUP_COUNT, int(group)))
    if speed is not None:
        cfg[3] = max(1, min(5, int(speed)))
    if brightness is not None:
        cfg[4] = max(0, min(5, int(brightness)))
    return bytes(cfg)


def build_byk_group_mask(group, slots):
    """Build the 127-byte report-11 group mask: [0x0B, group, 7/0 for slots 0..124]."""
    group = max(1, min(BYK_GROUP_COUNT, int(group)))
    lit = sorted({int(s) for s in (slots or []) if 0 <= int(s) < BYK_MATRIX - 1})
    pkt = bytearray(BYK_MATRIX + 1)
    pkt[0] = KEY_RGB_REPORT
    pkt[1] = group
    for slot in lit:
        pkt[2 + slot] = 7
    return bytes(pkt)


def resolve_byk_slots(keymap_table, tokens):
    """Map key names ('a', 'esc', 'up'), hex usages ('0x04') or 'slot:N' to matrix slots."""
    by_usage = {}
    for slot, (usage, _aux) in enumerate(keymap_table):
        if usage and usage not in by_usage:
            by_usage[usage] = slot
    name_to_usage = {}
    for usage, name in KBD_NAMES.items():
        name_to_usage.setdefault(name.lower(), usage)
    slots = set()
    for tok in tokens:
        t = str(tok).strip().lower()
        if not t:
            continue
        if t.startswith("slot:"):
            slots.add(int(t.split(":", 1)[1], 0))
            continue
        if t.startswith("0x"):
            usage = int(t, 16)
        else:
            usage = name_to_usage.get(t)
            if usage is None:
                raise ValueError(f"unknown key {tok!r}")
        if usage not in by_usage:
            raise ValueError(f"key {tok!r} (usage 0x{usage:02X}) not in the live keymap")
        slots.add(by_usage[usage])
    if not slots:
        raise ValueError("no keys given")
    bad = [x for x in slots if not 0 <= x < BYK_MATRIX - 1]
    if bad:
        raise ValueError(f"slot out of report-11 mask range: {bad}")
    return slots


def _flag_value(argv, name):
    """Tiny --flag value helper for the experimental BYK901 commands."""
    if name in argv:
        i = argv.index(name)
        if i + 1 >= len(argv):
            raise ValueError(f"{name} needs a value")
        return argv[i + 1]
    return None


# Default slot -> HID usage map from the recovered TKL layout (used by the simulator).
DEFAULT_SLOT_USAGE = {
    1: 0x35, 2: 0x2b, 3: 0x39, 6: 0x29, 7: 0x1e, 8: 0x14, 9: 0x04, 10: 0x1d, 12: 0x3a,
    13: 0x1f, 14: 0x1a, 15: 0x16, 16: 0x1b, 18: 0x3b, 19: 0x20, 20: 0x08, 21: 0x07, 22: 0x06,
    24: 0x3c, 25: 0x21, 26: 0x15, 27: 0x09, 28: 0x19, 30: 0x3d, 31: 0x22, 32: 0x17, 33: 0x0a,
    34: 0x05, 35: 0x2c, 36: 0x3e, 37: 0x23, 38: 0x1c, 39: 0x0b, 40: 0x11, 42: 0x3f, 43: 0x24,
    44: 0x18, 45: 0x0d, 46: 0x10, 48: 0x40, 49: 0x25, 50: 0x0c, 51: 0x0e, 52: 0x36, 54: 0x41,
    55: 0x26, 56: 0x12, 57: 0x0f, 58: 0x37, 59: 0xb0, 60: 0x42, 61: 0x27, 62: 0x13, 63: 0x33,
    64: 0x38, 65: 0x65, 66: 0x43, 67: 0x2d, 68: 0x2f, 69: 0x34, 70: 0x87, 72: 0x44, 73: 0x2e,
    74: 0x30, 78: 0x45, 79: 0x2a, 80: 0x31, 81: 0x28, 84: 0x46, 85: 0x49, 86: 0x4c, 89: 0x50,
    90: 0x47, 91: 0x4a, 92: 0x4d, 94: 0x52, 95: 0x51, 96: 0x48, 97: 0x4b, 98: 0x4e, 101: 0x4f,
}


def build_sim_keymap():
    """Synthesize a 505-byte COL05 report from DEFAULT_SLOT_USAGE (for SimK552)."""
    raw = bytearray(KEYMAP_LEN)
    raw[0] = KEYMAP_REPORT
    for slot, usage in DEFAULT_SLOT_USAGE.items():
        raw[1 + 4 * slot + 1] = 0x01  # aux
        raw[1 + 4 * slot + 2] = usage & 0xFF
    return bytes(raw)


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

    def write_game_mask(self, packet):
        """Write a full 127-byte BYK901 report-11 group mask (includes id at [0])."""
        return self._set(self.h_rgb, KEY_RGB_REPORT, bytes(packet), KEY_RGB_LEN)

    # ---- keymap (COL05 / report 9) ----
    def read_keymap(self):
        return self._get(self.h_map, KEYMAP_REPORT, KEYMAP_LEN)

    def keymap_table(self):
        return parse_keymap_report(self.read_keymap())


class SimK552:
    """In-memory stand-in for a K552 — same surface as K552, no HID / OS needed.

    Mirrors the firmware quirks documented in PROTOCOL.md: entering custom mode
    (0x14) works, streaming colours flips the stored brightness byte to 0xFF, and
    the streamed palette is stored but never rendered.
    """

    def __init__(self, config=None):
        self._cfg = bytearray(config if config is not None else self.default_config())
        self._keymap = build_sim_keymap()
        self.palette = [(0, 0, 0)] * TOTAL_SLOTS
        self._chunk_cursor = 0
        self.last_mask = None

    @staticmethod
    def default_config():
        cfg = bytearray(CFG_LEN)
        cfg[0] = CFG_REPORT
        cfg[1] = 0x02  # dark / factory default (optically verified)
        cfg[2], cfg[3], cfg[4] = 2, 3, 3
        return bytes(cfg)

    def close(self):
        pass

    def read_config(self):
        return bytes(self._cfg)

    def write_config(self, cfg):
        data = bytes(cfg)[:CFG_LEN]
        if len(data) < CFG_LEN:
            data = data + bytes(CFG_LEN - len(data))
        self._cfg[:] = data
        return True

    def get_mode(self):
        return self.read_config()[1]

    def set_effect(self, mode=None, brightness=None, speed=None, direction=None,
                   color=None, random_color=None):
        cfg = apply_effect_to_config(
            self.read_config(), mode=mode, brightness=brightness, speed=speed,
            direction=direction, color=color, random_color=random_color,
        )
        return self.write_config(cfg)

    def set_custom_colors(self, slots):
        self.set_effect(MODES["custom"])
        ok = True
        for i, data in enumerate(build_rgb_chunks(slots)):
            base = i * KEYS_PER_WRITE
            for j in range(KEYS_PER_WRITE):
                r, g, b = data[j * 3], data[j * 3 + 1], data[j * 3 + 2]
                self.palette[base + j] = (r, g, b)
            self._chunk_cursor += 1
            ok &= True
        if self._cfg[1] == MODES["custom"]:
            self._cfg[2] = 0xFF  # observed firmware quirk after streaming
        return ok

    def custom_solid(self, rgb):
        return self.set_custom_colors([tuple(rgb)] * TOTAL_SLOTS)

    def write_game_mask(self, packet):
        pkt = bytes(packet)
        if len(pkt) != KEY_RGB_LEN or pkt[0] != KEY_RGB_REPORT:
            raise ValueError(f"BYK mask must be {KEY_RGB_LEN} bytes starting with report {KEY_RGB_REPORT}")
        self.last_mask = pkt
        return True

    def read_keymap(self):
        return bytes(self._keymap)

    def keymap_table(self):
        return parse_keymap_report(self.read_keymap())


def hex_rgb(s):
    s = s.strip().lstrip("#")
    if len(s) != 6:
        raise ValueError(f"expected 6-digit hex RGB, got {s!r}")
    return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)


def main():
    raw_args = sys.argv[1:]
    simulated = "--sim" in raw_args
    args = [a for a in raw_args if a != "--sim"]
    if not args or args[0] in ("-h", "--help", "help"):
        print(__doc__)
        return
    if args[0] in ("presets", "list-presets"):
        for name, p in PRESETS.items():
            print(f"{name:9s} {p['label']:15s} mode 0x{p['mode']:02X} bri {p['brightness']} speed {p['speed']} dir {p['direction']}")
        return
    if simulated:
        print("[sim] in-memory K552 — nothing is written to hardware")
    kb = SimK552() if simulated else K552()
    try:
        cmd = args[0]
        if cmd == "info":
            cfg = kb.read_config()
            mode = cfg[1]
            name = mode_name(mode)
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
        elif cmd == "preset":
            if len(args) < 2:
                print("usage: k552.py [--sim] preset <" + "|".join(PRESETS) + ">")
            else:
                name = args[1]
                try:
                    kb.set_effect(**preset_effect(name))
                except ValueError as exc:
                    print(f"error: {exc}")
                else:
                    p = PRESETS[name]
                    print(f"ok - preset {name} ({p['label']}): mode 0x{p['mode']:02X} bri {p['brightness']} speed {p['speed']} dir {p['direction']}")
        elif cmd == "byk-info":
            cfg = kb.read_config()
            b = parse_byk_config(cfg)
            print(f"config      : {cfg.hex(' ')}")
            print(f"legacy EV2  : mode 0x{cfg[1]:02X} ({mode_name(cfg[1])}), byte2 {cfg[2]}, speed {cfg[3]}, dir {cfg[4]}")
            print(f"BYK901      : mode {b['mode']} ({b['mode_name']}), group {b['group']}, speed {b['speed']}, brightness {b['brightness']}")
            print(f"custom mode : {b['custom']} (paintable wire groups: {BYK_CUSTOM_GROUPS[0]}..{BYK_CUSTOM_GROUPS[-1]})")
        elif cmd == "byk-light":
            try:
                orig = kb.read_config()
                cfg = apply_byk_effect(
                    orig,
                    mode=_flag_value(args, "--mode"), group=_flag_value(args, "--group"),
                    speed=_flag_value(args, "--speed"), brightness=_flag_value(args, "--brightness"),
                )
                if cfg == orig:
                    print("nothing to change — pass --mode / --group / --speed / --brightness")
                else:
                    print("original   :", orig.hex(" "), "(restore: python k552.py writecfg <hex>)")
                    kb.write_config(cfg)
                    r = parse_byk_config(kb.read_config())
                    print(f"ok - BYK901 mode {r['mode']} ({r['mode_name']}) group {r['group']} speed {r['speed']} brightness {r['brightness']}")
            except (ValueError, TypeError) as exc:
                print(f"error: {exc}")
        elif cmd == "byk-game":
            if len(args) < 3:
                print("usage: k552.py [--sim] byk-game <group 1-15> <key...>   (e.g. byk-game 9 esc w a s d)")
            else:
                try:
                    group = int(args[1], 0)
                    if group not in BYK_CUSTOM_GROUPS:
                        print(f"warning: group {group} — paint_groups 0x7f00 exposes wire groups {BYK_CUSTOM_GROUPS}" )
                    slots = resolve_byk_slots(kb.keymap_table(), args[2:])
                    orig = kb.read_config()
                    print("original   :", orig.hex(" "), "(restore: python k552.py writecfg <hex>)")
                    kb.write_config(apply_byk_effect(orig, mode=BYK_CUSTOM_MODE, group=group))
                    pkt = build_byk_group_mask(group, slots)
                    kb.write_game_mask(pkt)
                    print(f"ok - BYK901 custom mode 4, group {group}: lit {len(slots)} slot(s) {sorted(slots)}")
                    print(f"report 11  : {pkt[:16].hex(' ')} ... ({sum(1 for b in pkt[2:] if b)} keys lit of {len(pkt) - 2})")
                except (ValueError, TypeError) as exc:
                    print(f"error: {exc}")
        elif cmd == "writecfg":
            if len(args) < 2:
                print("usage: k552.py [--sim] writecfg <42-byte config hex>")
            else:
                try:
                    data = bytes.fromhex(args[1].replace(" ", ""))
                except ValueError as exc:
                    print(f"error: bad hex: {exc}")
                else:
                    if len(data) != CFG_LEN:
                        print(f"error: expected {CFG_LEN} bytes, got {len(data)}")
                    else:
                        kb.write_config(data)
                        back = kb.read_config()
                        print("ok - written:", back.hex(" "), "| read-back matches:", back == data)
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
