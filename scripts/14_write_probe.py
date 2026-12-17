"""Write-path experiment on COL06 feature report id 10 (42 bytes).

Step 1: read current config, echo it back unchanged (validates write channel).
Step 2: modify the mode byte to 0x04 (spectrum cycle) and write.
Step 3: read back to confirm.
Watch the keyboard LEDs during this run!
"""
import ctypes
from ctypes import wintypes
import pywinusb.hid as pyhid

hid = ctypes.WinDLL("hid")
kernel32 = ctypes.WinDLL("kernel32")
INVALID_HANDLE = wintypes.HANDLE(-1)

VID, PID = 0x258A, 0x002A
REPORT_ID = 10
REPORT_LEN = 42


def open_col():
    for d in pyhid.find_all_hid_devices():
        if d.vendor_id == VID and d.product_id == PID and "&col06" in d.device_path.lower():
            h = kernel32.CreateFileW(d.device_path, 0xC0000000 | 0x40000000, 3, None, 3, 0, None)
            if h not in (INVALID_HANDLE, -1):
                return h
    return None


def read_cfg(h):
    buf = ctypes.create_string_buffer(REPORT_LEN)
    buf[0] = bytes([REPORT_ID])
    ok = hid.HidD_GetFeature(h, buf, REPORT_LEN)
    return (buf.raw[:REPORT_LEN] if ok else None), kernel32.GetLastError()


def write_cfg(h, data):
    buf = ctypes.create_string_buffer(bytes(data), REPORT_LEN)
    ok = hid.HidD_SetFeature(h, buf, REPORT_LEN)
    return ok, kernel32.GetLastError()


def main():
    h = open_col()
    if not h:
        print("cannot open COL06")
        return
    try:
        cur, e = read_cfg(h)
        if cur is None:
            print(f"read failed err={e}")
            return
        print(f"current config: {cur.hex(' ')}")

        # step 1: echo write (identical content)
        ok, e = write_cfg(h, cur)
        print(f"echo write: {'OK' if ok else f'fail err={e}'}")
        if ok:
            back, e2 = read_cfg(h)
            print(f"read back:   {back.hex(' ')}  same={back == cur}")

        # step 2: change mode byte to 0x04 (spectrum cycle)
        if ok:
            import time
            print("\n>>> WATCH THE KEYBOARD: changing mode byte to 0x04 (spectrum)...")
            mod = bytearray(cur)
            mod[1] = 0x04  # byte after report id
            ok2, e2 = write_cfg(h, bytes(mod))
            print(f"mode write: {'OK' if ok2 else f'fail err={e2}'}")
            time.sleep(1.5)
            back, e2 = read_cfg(h)
            print(f"read back:   {back.hex(' ')}")
            time.sleep(2)

            # step 3: restore original
            print("restoring original config...")
            ok3, e3 = write_cfg(h, cur)
            print(f"restore: {'OK' if ok3 else f'fail err={e3}'}")
    finally:
        kernel32.CloseHandle(h)


if __name__ == "__main__":
    main()
