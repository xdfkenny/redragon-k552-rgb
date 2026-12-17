#!/usr/bin/env python3
"""Raw control-transfer access to the K552 (258a:002a) via pyusb in WSL."""
import sys, time
import usb.core, usb.util

VID, PID = 0x258A, 0x002A

dev = usb.core.find(idVendor=VID, idProduct=PID)
if dev is None:
    print("device not found"); sys.exit(1)
print("device:", hex(dev.idVendor), hex(dev.idProduct), "configs:", dev.bNumConfigurations)
for cfg in dev:
    for itf in cfg:
        print(f"  interface {itf.bInterfaceNumber}: class {itf.bInterfaceClass}, endpoints:",
              [f"{ep.bEndpointAddress:#04x}" for ep in itf])

# Detach kernel driver on interface 1 (vendor interface) if bound
if dev.is_kernel_driver_active(1):
    print("detaching kernel driver on interface 1")
    dev.detach_kernel_driver(1)
try:
    dev.set_configuration()
    print("configuration set")
except Exception as e:
    print("set_configuration skipped:", e)
try:
    import usb.util
    if dev.get_active_configuration() is None:
        raise RuntimeError
except Exception:
    print("(no active configuration info — continuing)")

# GET_REPORT(feature, id 10) from interface 1
def get_feature(intf, rid, length):
    return dev.ctrl_transfer(0xA1, 0x01, (0x03 << 8) | rid, intf, length)

def set_feature(intf, rid, data):
    return dev.ctrl_transfer(0x21, 0x09, (0x03 << 8) | rid, intf, bytes([rid]) + bytes(data))

def set_output(intf, rid, data):
    return dev.ctrl_transfer(0x21, 0x09, (0x02 << 8) | rid, intf, bytes([rid]) + bytes(data))

try:
    r = get_feature(1, 10, 42)
    print("GET_FEATURE(10) on intf1:", bytes(r).hex(" "))
except Exception as e:
    print("GET_FEATURE(10) intf1 failed:", e)

try:
    r = get_feature(1, 9, 505)
    print("GET_FEATURE(9) intf1:", bytes(r[:12]).hex(" "), "...")
except Exception as e:
    print("GET_FEATURE(9) intf1 failed:", e)
