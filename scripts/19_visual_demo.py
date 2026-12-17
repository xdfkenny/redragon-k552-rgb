"""Labeled visual validation demo. Watch the keyboard!

Phases (5 s each, then restore):
  A: custom mode, ALL keys solid RED     -> verifies per-key RGB + byte order
  B: mode 6, static color RED            -> verifies static mode + color bytes
  C: mode 4, spectrum (colorless)        -> rainbow animation
  D: mode 5, breathing GREEN             -> pulsing green
"""
import ctypes
import time
from ctypes import wintypes

import pywinusb.hid as pyhid

hid = ctypes.WinDLL("hid")
kernel32 = ctypes.WinDLL("kernel32")
VID, PID = 0x258A, 0x002A
INVALID = -1


def open_col(tag):
    for d in pyhid.find_all_hid_devices():
        if d.vendor_id == VID and d.product_id == PID and tag in d.device_path.lower():
            h = kernel32.CreateFileW(d.device_path, 0xC0000000 | 0x40000000, 3, None, 3, 0, None)
            if h not in (INVALID, -1):
                return h
    return None


cfg_h = open_col("&col06")
rgb_h = open_col("&col07")
assert cfg_h and rgb_h


def read_cfg():
    b = ctypes.create_string_buffer(42)
    b[0] = bytes([10])
    return b.raw[:42] if hid.HidD_GetFeature(cfg_h, b, 42) else None


def write_cfg(data):
    payload = bytes(data)
    if payload[0] == 10:
        payload = payload[1:]
    b = ctypes.create_string_buffer(bytes([10]) + payload, 42)
    return bool(hid.HidD_SetFeature(cfg_h, b, 42))


def write_rgb(payload):
    b = ctypes.create_string_buffer(bytes([11]) + bytes(payload), 127)
    return bool(hid.HidD_SetFeature(rgb_h, b, 127))


def custom_solid(rgb):
    write_cfg([0x14, 1, 3, 3])
    time.sleep(0.1)
    data = []
    for _ in range(42):
        data += list(rgb)
    for _ in range(3):
        write_rgb(data)
        time.sleep(0.05)


def show(label, cfg_bytes, hold=5.0):
    print(f"\n>>> PHASE {label} — LOOK NOW: {phase_text[label]}")
    write_cfg(cfg_bytes)
    time.sleep(hold)


orig = read_cfg()
print("original config:", orig.hex(" "))

phase_text = {
    "A": "ALL keys should be SOLID RED (custom per-key mode)",
    "B": "solid RED via onboard static mode",
    "C": "rainbow / color-cycling animation (spectrum)",
    "D": "pulsing GREEN (breathing)",
}

try:
    print("\n=== visual demo starting — watch the keyboard for ~25 s ===")
    custom_solid((255, 0, 0))
    print("    (A wrote: custom mode + 3x42 red keys)")
    time.sleep(5)

    show("B", [0x06, 1, 3, 3, 0, 0xFF, 0x00, 0x00])
    show("C", [0x04, 1, 3, 3, 0, 0, 0, 0])
    show("D", [0x05, 1, 3, 3, 0, 0x00, 0xFF, 0x00])
finally:
    print("\nrestoring original config...")
    write_cfg(orig)
    time.sleep(0.8)
    final = read_cfg()
    if final[2] == 0xFF:  # leaving custom mode may set brightness 0xFF
        write_cfg(bytes([orig[0], orig[1], orig[2]]) + bytes(final[3:]))
        time.sleep(0.5)
        final = read_cfg()
    print("final config:", final.hex(" "), "| original:", orig.hex(" "), "| restored:", final == orig)
