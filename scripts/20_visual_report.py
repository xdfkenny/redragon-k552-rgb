"""Interactive visual validation reporter — run this while WATCHING the keyboard.

Unlike `python k552.py demo` (fixed 5 s phases), this script is user-paced:
each phase starts, then waits for YOU to press Enter after you've looked,
then asks what you saw. Answers are written to docs/visual_validation.md.

Phases:
  A: custom mode, all keys solid red   (per-key RGB + byte order test)
  B: mode 6 static, red                (static mode + color bytes)
  C: mode 4                            (spectrum/rainbow)
  D: mode 5 breathing, green           (breathing)

Config is restored automatically at the end (and on Ctrl+C).
"""
import ctypes
import datetime
import sys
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
if not cfg_h or not rgb_h:
    print("K552 not found (need COL06 + COL07)")
    sys.exit(1)


def read_cfg():
    b = ctypes.create_string_buffer(42)
    b[0] = bytes([10])
    return b.raw[:42] if hid.HidD_GetFeature(cfg_h, b, 42) else None


def write_cfg(data):
    payload = bytes(data)
    if payload and payload[0] == 10:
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


def main():
    orig = read_cfg()
    answers = {}
    print("=" * 64)
    print("VISUAL VALIDATION - watch the keyboard during each phase.")
    print("Each phase holds until you press Enter, then asks what you saw.")
    print("=" * 64)
    try:
        print("\n--- PHASE A: custom per-key mode, ALL keys -> solid red ---")
        custom_solid((255, 0, 0))
        input("Looked? Press Enter... ")
        answers["A_color"] = input("What color were the keys? (r=red / g=green / b=blue / n=no change): ").strip().lower()
        if answers["A_color"] == "g":
            print("  -> byte order should be G,R,B (will note in docs)")
        elif answers["A_color"] == "b":
            print("  -> byte order should be B,G,R (will note in docs)")

        print("\n--- PHASE B: onboard mode 6 (static), red ---")
        write_cfg([0x06, 1, 3, 3, 0, 0xFF, 0x00, 0x00])
        input("Looked? Press Enter... ")
        answers["B_static_red"] = input("All keys solid red? (y/n/describe): ").strip().lower()

        print("\n--- PHASE C: onboard mode 4 (spectrum) ---")
        write_cfg([0x04, 1, 3, 3, 0, 0, 0, 0])
        input("Looked? Press Enter... ")
        answers["C_rainbow"] = input("Rainbow/color-cycle animation? (y/n/describe): ").strip().lower()

        print("\n--- PHASE D: onboard mode 5 (breathing), green ---")
        write_cfg([0x05, 1, 3, 3, 0, 0x00, 0xFF, 0x00])
        input("Looked? Press Enter... ")
        answers["D_breathing_green"] = input("Pulsing green? (y/n/describe): ").strip().lower()
    finally:
        print("\nrestoring original config...")
        write_cfg(orig)
        time.sleep(0.8)
        final = read_cfg()
        if final and final[2] == 0xFF:
            cfg = bytearray(final)
            cfg[2] = orig[2]
            write_cfg(cfg)
            time.sleep(0.5)
            final = read_cfg()
        ok = final == orig
        print("restored:", (final or b"").hex(" "), "== original:", ok)

    lines = [
        "# Visual validation results",
        "",
        f"- date: {datetime.datetime.now().isoformat(timespec='seconds')}",
        f"- config restored: {ok}",
        "",
        "| Phase | Written | Observed |",
        "|-------|---------|----------|",
        f"| A | custom mode, all slots solid (255,0,0) | color: {answers.get('A_color','?')} |",
        f"| B | mode 0x06 static, color FF0000 | solid red: {answers.get('B_static_red','?')} |",
        f"| C | mode 0x04 spectrum | rainbow: {answers.get('C_rainbow','?')} |",
        f"| D | mode 0x05 breathing, color 00FF00 | pulsing green: {answers.get('D_breathing_green','?')} |",
        "",
        "Interpretation: A=r confirms RGB byte order; A=g means G,R,B; A=b means B,G,R.",
        "B/C/D=y confirms mode table entries for static/spectrum/breathing.",
    ]
    out = r"D:\keyboard reverse\docs\visual_validation.md"
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"\nanswers saved -> {out}")


if __name__ == "__main__":
    main()
