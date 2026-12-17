"""Interactive mode sweep on the live lighting config (COL06 / report 10).

Cycles the mode byte through candidate values with 2s pauses, printing a
timestamp for each so the user can correlate what they see. Restores the
original config at the end (even on Ctrl+C).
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
    ok = hid.HidD_GetFeature(h, buf, ln)
    return buf.raw[:ln] if ok else None


def write_cfg(h, data, rid=10, ln=42):
    buf = ctypes.create_string_buffer(bytes(data), ln)
    return bool(hid.HidD_SetFeature(h, buf, ln))


MODE_NAMES = {1: "wave (short)", 2: "wave (long)", 3: "color wheel", 4: "spectrum",
              5: "breathing", 6: "static", 7: "reactive", 8: "ripple"}


def main():
    h = open_col06()
    if not h:
        print("cannot open COL06")
        return
    orig = read_cfg(h)
    print(f"original config: {orig.hex(' ')}")
    try:
        t0 = time.time()
        for mode in range(1, 9):
            cfg = bytearray(orig)
            cfg[1] = mode
            ok = write_cfg(h, cfg)
            stamp = time.strftime("%H:%M:%S")
            print(f"[{stamp}] mode byte=0x{mode:02X} ({MODE_NAMES.get(mode, '?')}) write={'OK' if ok else 'FAIL'}  <-- watch now")
            time.sleep(2.2)
    finally:
        print("\nrestoring original...")
        write_cfg(h, orig)
        time.sleep(0.5)
        now = read_cfg(h)
        print(f"restored: {now.hex(' ')}  same_as_original={now == orig}")
        kernel32.CloseHandle(h)


if __name__ == "__main__":
    main()
