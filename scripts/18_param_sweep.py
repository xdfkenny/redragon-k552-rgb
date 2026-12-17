"""Probe config parameter semantics on COL06/report 10.

Candidate layout (EVision-V2-like): [rid][mode][brightness][speed][direction]
[?][R][G][B]...  Sweep each candidate parameter briefly, restore original.
"""
import ctypes
import time
from ctypes import wintypes
import pywinusb.hid as pyhid

hid = ctypes.WinDLL("hid")
kernel32 = ctypes.WinDLL("kernel32")
INVALID_HANDLE = wintypes.HANDLE(-1)
VID, PID = 0x258A, 0x002A


def open_col06():
    for d in pyhid.find_all_hid_devices():
        if d.vendor_id == VID and d.product_id == PID and "&col06" in d.device_path.lower():
            h = kernel32.CreateFileW(d.device_path, 0xC0000000 | 0x40000000, 3, None, 3, 0, None)
            if h not in (INVALID_HANDLE, -1):
                return h
    return None


def read_cfg(h, rid=10, ln=42):
    buf = ctypes.create_string_buffer(ln)
    buf[0] = bytes([rid])
    return buf.raw[:ln] if hid.HidD_GetFeature(h, buf, ln) else None


def write_cfg(h, data, rid=10, ln=42):
    buf = ctypes.create_string_buffer(bytes(data), ln)
    return bool(hid.HidD_SetFeature(h, buf, ln))


def main():
    h = open_col06()
    orig = read_cfg(h)
    print(f"original: {orig.hex(' ')}")
    try:
        t0 = time.time()
        # --- brightness sweep (byte 2): 0x00..0x04 on STATIC-like mode ---
        print("\n-- brightness sweep (byte[2]), mode=6 static, color=red --")
        for v in (0x00, 0x01, 0x02, 0x03, 0x04):
            cfg = bytearray(orig)
            cfg[1] = 6            # static
            cfg[2] = v            # brightness candidate
            cfg[5], cfg[6], cfg[7] = 0xFF, 0x00, 0x00  # red
            print(f"[{time.strftime('%H:%M:%S')}] brightness=0x{v:02X} {'OK' if write_cfg(h, cfg) else 'FAIL'} <-- watch")
            time.sleep(1.8)

        # --- speed sweep (byte 3) on breathing ---
        print("\n-- speed sweep (byte[3]), mode=5 breathing, color=green --")
        for v in (0x00, 0x02, 0x04, 0x05):
            cfg = bytearray(orig)
            cfg[1] = 5
            cfg[3] = v
            cfg[5], cfg[6], cfg[7] = 0x00, 0xFF, 0x00
            print(f"[{time.strftime('%H:%M:%S')}] speed=0x{v:02X} {'OK' if write_cfg(h, cfg) else 'FAIL'} <-- watch")
            time.sleep(1.8)

        # --- static color test: blue ---
        print("\n-- static blue --")
        cfg = bytearray(orig)
        cfg[1] = 6
        cfg[5], cfg[6], cfg[7] = 0x00, 0x00, 0xFF
        print(f"[{time.strftime('%H:%M:%S')}] static blue {'OK' if write_cfg(h, cfg) else 'FAIL'} <-- watch")
        time.sleep(2.0)
    finally:
        print("\nrestoring original...")
        write_cfg(h, orig)
        time.sleep(0.5)
        print(f"restored: {read_cfg(h).hex(' ')} == orig: {read_cfg(h) == orig}")
        kernel32.CloseHandle(h)


if __name__ == "__main__":
    main()
