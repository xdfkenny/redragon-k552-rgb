#!/usr/bin/env python3
"""Focused probes with exact report sizes."""
import time
import usb.core

VID, PID = 0x258A, 0x002A
INTF = 1
dev = usb.core.find(idVendor=VID, idProduct=PID)
if dev.is_kernel_driver_active(INTF):
    dev.detach_kernel_driver(INTF)

def packet(cmd, size=0, offset=0, data=b""):
    b = bytearray(64)
    b[0] = 4
    b[3] = cmd
    b[4] = size
    b[5] = offset & 0xFF
    b[6] = (offset >> 8) & 0xFF
    d = data[:56]
    b[8:8 + len(d)] = d
    chk = sum(b[3:]) & 0xFFFF
    b[1] = chk & 0xFF
    b[2] = (chk >> 8) & 0xFF
    return bytes(b)

print("A. GET feature 10, len 42:")
try:
    r = dev.ctrl_transfer(0xA1, 0x01, (3 << 8) | 10, INTF, 42)
    print("   OK:", bytes(r).hex(" ")[:40])
except Exception as e:
    print("   FAIL:", e)

print("B. GET feature 4, len 42:")
try:
    r = dev.ctrl_transfer(0xA1, 0x01, (3 << 8) | 4, INTF, 42)
    print("   OK:", bytes(r).hex(" ")[:40])
except Exception as e:
    print("   FAIL:", e)

print("C. GET feature 4, len 65:")
try:
    r = dev.ctrl_transfer(0xA1, 0x01, (3 << 8) | 4, INTF, 65)
    print("   OK:", bytes(r).hex(" ")[:40])
except Exception as e:
    print("   FAIL:", e)

print("D. SET output 4, len 65 (probe packet cmd 3):")
try:
    n = dev.ctrl_transfer(0x21, 0x09, (2 << 8) | 4, INTF, bytes([4]) + packet(3))
    print("   OK, wrote", n, "bytes")
    time.sleep(0.1)
    try:
        r = dev.read(0x82, 64, 300)
        print("   EP response:", bytes(r).hex(" ")[:60])
    except Exception as e:
        print("   no EP response:", e)
except Exception as e:
    print("   FAIL:", e)

print("E. SET output 4, len 64:")
try:
    n = dev.ctrl_transfer(0x21, 0x09, (2 << 8) | 4, INTF, packet(3))
    print("   OK, wrote", n, "bytes")
    time.sleep(0.1)
    try:
        r = dev.read(0x82, 64, 300)
        print("   EP response:", bytes(r).hex(" ")[:60])
    except Exception as e:
        print("   no EP response:", e)
except Exception as e:
    print("   FAIL:", e)
