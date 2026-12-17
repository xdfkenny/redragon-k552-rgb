#!/usr/bin/env python3
"""EVision V2 protocol over Linux hidraw (write + read, report id 4)."""
import os, sys, time, select

def packet(cmd, size=0, offset=0, data=b""):
    b = bytearray(64)
    b[0] = 4  # report id
    b[3] = cmd
    b[4] = size
    b[5] = offset & 0xFF
    b[6] = (offset >> 8) & 0xFF
    b[7] = 0
    d = data[:56]
    b[8:8 + len(d)] = d
    chk = sum(b[3:]) & 0xFFFF
    b[1] = chk & 0xFF
    b[2] = (chk >> 8) & 0xFF
    return bytes(b)

def open_devices():
    out = []
    for d in sorted(os.listdir("/dev")):
        if d.startswith("hidraw"):
            out.append(os.path.join("/dev", d))
    return out

def main():
    nodes = open_devices()
    print("hidraw:", nodes)
    results = {}
    for path in nodes:
        fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)
        # READ_CAPABILITIES (cmd 3)
        try:
            os.write(fd, packet(3))
            time.sleep(0.15)
            try:
                r = os.read(fd, 64)
                results[path] = ("caps", bytes(r).hex(" "))
            except BlockingIOError:
                results[path] = ("caps", "no-response")
        except OSError as e:
            results[path] = ("caps", f"write-err {e.errno} {e.strerror}")
        os.close(fd)
    for k, v in results.items():
        print(k, "→", v)

if __name__ == "__main__":
    main()
