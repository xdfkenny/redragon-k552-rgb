#!/usr/bin/env python3
"""EVision V2 protocol probe over Linux hidraw for the K552 (258a:002a)."""
import fcntl, os, sys, time

def _ioc(direction, typ, nr, size):
    return (direction << 30) | (size << 16) | (ord(typ) << 8) | nr

def hidocs_feature_set(n):  return _ioc(1, ord("H"), 0x06, n)
def hidocs_feature_get(n):  return _ioc(3, ord("H"), 0x07, n)

def nodes():
    out = []
    for d in sorted(os.listdir("/dev")):
        if not d.startswith("hidraw"):
            continue
        p = f"/dev/{d}"
        try:
            uev = open(f"/sys/class/hidraw/{d}/device/uevent").read()
        except OSError:
            uev = ""
        hid_id = ""
        for line in uev.splitlines():
            if line.startswith("HID_ID="):
                hid_id = line
        out.append((p, hid_id))
    return out

def main():
    print("hidraw nodes:")
    for p, hid_id in nodes():
        print(" ", p, hid_id)

    for path, hid_id in nodes():
        if "258A" not in hid_id.upper() and "258a" not in hid_id:
            continue
        fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)
        print(f"\n== {path} ({hid_id}) ==")
        # feature GET report 10 (config), 42 bytes + report id
        try:
            buf = bytearray(43)
            buf[0] = 10
            r = fcntl.ioctl(fd, hidocs_feature_get(43), bytes(buf))
            print("  feature GET 10:", bytes(r[:12]).hex(" "), "...")
        except OSError as e:
            print("  feature GET 10 failed:", e.errno, e.strerror)
        try:
            buf = bytearray(506)
            buf[0] = 9
            r = fcntl.ioctl(fd, hidocs_feature_get(506), bytes(buf))
            print("  feature GET 9 :", bytes(r[:8]).hex(" "), "...")
        except OSError as e:
            print("  feature GET 9 failed:", e.errno, e.strerror)
        os.close(fd)

if __name__ == "__main__":
    main()
