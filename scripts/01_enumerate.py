"""Enumerate HID collections of VID 0x258A PID 0x002A via raw Windows HID API.

For every top-level collection (COLnn) we print: usage page, usage, and
input/output/feature report byte lengths (as Windows caps report them).
No third-party deps: ctypes + hid.dll + setupapi.dll only.
"""
import ctypes
from ctypes import wintypes

hid = ctypes.WinDLL("hid")
setupapi = ctypes.WinDLL("setupapi")
kernel32 = ctypes.WinDLL("kernel32")

GUID_DEVINTERFACE_HID = ctypes.c_buffer(
    "{4d1e55b2-f16f-11cf-88cb-001111000030}".encode())  # placeholder, replaced below
# Correct: define GUID struct
class GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_ulong),
                ("Data2", ctypes.c_ushort),
                ("Data3", ctypes.c_ushort),
                ("Data4", ctypes.c_ubyte * 8)]
hid_guid = GUID(0x4d1e55b2, 0xf16f, 0x11cf,
                (ctypes.c_ubyte * 8)(0x88, 0xcb, 0x00, 0x11, 0x11, 0x00, 0x00, 0x30))

DIGCF_PRESENT = 0x2
DIGCF_DEVICEINTERFACE = 0x10
SPDRP = {"DESC": 0x0, "FRIENDLYNAME": 0xC, "MFG": 0xB, "SERVICE": 0x4}

class SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD),
                ("InterfaceClassGuid", GUID),
                ("Flags", wintypes.DWORD),
                ("Reserved", ctypes.c_size_t)]


class SP_DEVICE_INTERFACE_DETAIL_DATA_W(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD),
                ("DevicePath", wintypes.WCHAR * 512)]


class SP_DEVINFO_DATA(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD),
                ("ClassGuid", GUID),
                ("DevInst", wintypes.DWORD),
                ("Reserved", ctypes.c_size_t * 3)]

INVALID_HANDLE = wintypes.HANDLE(-1)
GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
OPEN_EXISTING = 3
FILE_SHARE_RW = 3


class HIDP_CAPS(ctypes.Structure):
    _fields_ = [
        ("Usage", ctypes.c_ushort), ("UsagePage", ctypes.c_ushort),
        ("InputReportByteLength", ctypes.c_ushort),
        ("OutputReportByteLength", ctypes.c_ushort),
        ("FeatureReportByteLength", ctypes.c_ushort),
        ("Reserved", ctypes.c_ushort * 17),
        ("NumberLinkCollectionNodes", ctypes.c_ushort),
        ("NumberInputButtonCaps", ctypes.c_ushort),
        ("NumberInputValueCaps", ctypes.c_ushort),
        ("NumberInputDataIndices", ctypes.c_ushort),
        ("NumberOutputButtonCaps", ctypes.c_ushort),
        ("NumberOutputValueCaps", ctypes.c_ushort),
        ("NumberOutputDataIndices", ctypes.c_ushort),
        ("NumberFeatureButtonCaps", ctypes.c_ushort),
        ("NumberFeatureValueCaps", ctypes.c_ushort),
        ("NumberFeatureDataIndices", ctypes.c_ushort),
    ]


def enumerate_hid_paths():
    hset = setupapi.SetupDiGetClassDevsW(
        ctypes.byref(hid_guid), None, None, DIGCF_PRESENT | DIGCF_DEVICEINTERFACE)
    paths = []
    idx = 0
    iface = SP_DEVICE_INTERFACE_DATA()
    iface.cbSize = ctypes.sizeof(iface)
    while setupapi.SetupDiEnumDeviceInterfaces(hset, None, ctypes.byref(hid_guid), idx, ctypes.byref(iface)):
        idx += 1
        need = wintypes.DWORD()
        setupapi.SetupDiGetDeviceInterfaceDetailW(hset, ctypes.byref(iface), None, 0,
                                                  ctypes.byref(need), None)
        detail = SP_DEVICE_INTERFACE_DETAIL_DATA_W()
        detail.cbSize = ctypes.sizeof(wintypes.DWORD)  # only cbSize before the string
        if setupapi.SetupDiGetDeviceInterfaceDetailW(hset, ctypes.byref(iface),
                                                     ctypes.byref(detail),
                                                     ctypes.sizeof(detail), None, None):
            paths.append(detail.DevicePath)
    setupapi.SetupDiDestroyDeviceInfoList(hset)
    return paths


def inspect(path):
    h = kernel32.CreateFileW(path, GENERIC_READ | GENERIC_WRITE, FILE_SHARE_RW,
                             None, OPEN_EXISTING, 0, None)
    if h == INVALID_HANDLE or h == -1:
        return None
    try:
        ppd = ctypes.c_void_p()
        if not hid.HidD_GetPreparsedData(h, ctypes.byref(ppd)):
            return None
        try:
            caps = HIDP_CAPS()
            if not hid.HidP_GetCaps(ppd, ctypes.byref(caps)):
                return None
            return caps
        finally:
            hid.HidD_FreePreparsedData(ppd)
    finally:
        kernel32.CloseHandle(h)


USAGE_PAGES = {0xFF1C: "SinoWealth vendor", 0xFF00: "Vendor-defined 0xFF00",
               0x0001: "Generic Desktop", 0x000C: "Consumer", 0x0006: "Keyboard/Keypad",
               0x0002: "Simulation", 0x0003: "VR", 0x0004: "Sport", 0x0005: "Game",
               0x0007: "Generic (kbd?)", 0x0008: "LED", 0x0009: "Button", 0x000A: "Ordinal",
               0x000B: "Telephony", 0x000D: "Digitizer", 0x000F: "PID", 0x0010: "Unicode",
               0x0014: "Sensor", 0x0015: "Lighting & Illumination", 0x0020: "Monitor",
               0x0040: "Medical", 0x0059: "Point of sale", 0x0060: "Video", 0x0080: "FIDO",
               0x0090: "Webcam", 0x0000: "Undefined"}


def main():
    vid, pid = 0x258A, 0x002A
    import pywinusb.hid as pyhid
    paths = [d.device_path for d in pyhid.find_all_hid_devices()]
    found = 0
    for p in paths:
        if f"vid_{vid:04x}&pid_{pid:04x}".lower() not in p.lower():
            continue
        found += 1
        caps = inspect(p)
        if not caps:
            print(f"[?] {p}  (could not read caps)")
            continue
        pg = USAGE_PAGES.get(caps.UsagePage, "?")
        print(f"[{found}] usage_page=0x{caps.UsagePage:04X} ({pg}) usage=0x{caps.Usage:04X}")
        print(f"    path={p}")
        print(f"    INPUT={caps.InputReportByteLength}  OUTPUT={caps.OutputReportByteLength}  "
              f"FEATURE={caps.FeatureReportByteLength}  link_collections={caps.NumberLinkCollectionNodes}")
    if not found:
        print("No matching device paths found")


if __name__ == "__main__":
    main()
