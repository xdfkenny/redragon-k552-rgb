#!/usr/bin/env python3
"""EVision V2 protocol over raw USB control transfers (WSL/pyusb)."""
import sys, time
import usb.core

VID, PID = 0x258A, 0x002A
INTF = 1

dev = usb.core.find(idVendor=VID, idProduct=PID)
if dev is None:
    print("not found"); sys.exit(1)
if dev.is_kernel_driver_active(INTF):
    dev.detach_kernel_driver(INTF)
try:
    dev.set_configuration()
except Exception as e:
    print("set_configuration:", e)

def packet(cmd, size=0, offset=0, data=b""):
    b = bytearray(64)
    b[0] = 4          # report id (EVision V2 REPORT_ID 4)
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

def query(cmd, size=0, offset=0, data=b"", tries=3):
    for _ in range(tries):
        try:
            dev.ctrl_transfer(0x21, 0x09, (0x02 << 8) | 4, INTF, packet(cmd, size, offset, data))
        except Exception as e:
            print("  write err:", e)
            time.sleep(0.05)
            continue
        time.sleep(0.08)
        try:
            r = dev.read(0x82, 64, 250)
            return bytes(r)
        except Exception:
            continue
    return None

print("== READ_CAPABILITIES (cmd 3) ==")
r = query(3)
if r:
    print("  resp:", r.hex(" "))
    if len(r) >= 10 and r[8] == 0xAA:
        print("  magic AA found at payload[0]!")
else:
    print("  no response")

print("== READ_CONFIG offset 0 (cmd 5, 8 bytes) ==")
r = query(5, 8, 0)
if r:
    print("  resp:", r.hex(" "))
