"""Enumerate every feature/input report ID + usage + bit size per collection
via HidP_GetButtonCaps / HidP_GetValueCaps on the preparsed data.
This reconstructs the report layout the descriptor defines."""
import ctypes
from ctypes import wintypes
import pywinusb.hid as pyhid

hid = ctypes.WinDLL("hid")
kernel32 = ctypes.WinDLL("kernel32")

hid.HidP_GetCaps.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
hid.HidP_GetButtonCaps.argtypes = [ctypes.c_int, ctypes.c_void_p,
                                   ctypes.POINTER(wintypes.USHORT), ctypes.c_void_p]
hid.HidP_GetValueCaps.argtypes = [ctypes.c_int, ctypes.c_void_p,
                                  ctypes.POINTER(wintypes.USHORT), ctypes.c_void_p]
hid.HidD_GetPreparsedData.argtypes = [wintypes.HANDLE, ctypes.POINTER(ctypes.c_void_p)]
hid.HidD_GetPreparsedData.restype = wintypes.BOOL
hid.HidD_FreePreparsedData.argtypes = [ctypes.c_void_p]

INVALID_HANDLE = wintypes.HANDLE(-1)
VID, PID = 0x258A, 0x002A

HidP_Input, HidP_Output, HidP_Feature = 0, 1, 2


class HIDP_BUTTON_CAPS(ctypes.Structure):
    _fields_ = [("UsagePage", ctypes.c_ushort),   # 0
                ("ReportID", ctypes.c_ubyte),     # 2
                ("IsAlias", ctypes.c_ubyte),      # 3
                ("BitField", ctypes.c_ushort),    # 4
                ("LinkCollection", ctypes.c_ushort),  # 6
                ("UsageMin", ctypes.c_ushort),    # 8 (Usage if !IsRange)
                ("UsageMax", ctypes.c_ushort),    # 10
                ("Reserved1", ctypes.c_ulong),    # 12
                ("StringMin", ctypes.c_ushort),   # 16
                ("StringMax", ctypes.c_ushort),   # 18
                ("DesignatorMin", ctypes.c_ushort),  # 20
                ("DesignatorMax", ctypes.c_ushort),  # 22
                ("DataIndexMin", ctypes.c_ushort),   # 24
                ("DataIndexMax", ctypes.c_ushort),   # 26
                ("Reserved2", ctypes.c_ubyte)]    # 28 (padded to 32)


class HIDP_VALUE_CAPS(ctypes.Structure):
    _fields_ = [("UsagePage", ctypes.c_ushort),   # 0
                ("ReportID", ctypes.c_ubyte),     # 2
                ("IsAlias", ctypes.c_ubyte),      # 3
                ("BitSize", ctypes.c_ushort),     # 4
                ("ReportCount", ctypes.c_ushort),  # 6
                ("UsageMin", ctypes.c_ushort),    # 8
                ("UsageMax", ctypes.c_ushort),    # 10
                ("Reserved1", ctypes.c_ulong),    # 12
                ("StringMin", ctypes.c_ushort),   # 16
                ("StringMax", ctypes.c_ushort),   # 18
                ("DesignatorMin", ctypes.c_ushort),  # 20
                ("DesignatorMax", ctypes.c_ushort),  # 22
                ("DataIndexMin", ctypes.c_ushort),   # 24
                ("DataIndexMax", ctypes.c_ushort),   # 26
                ("Reserved2", ctypes.c_ubyte),    # 28
                ("LogicalMin", ctypes.c_long),    # 32
                ("LogicalMax", ctypes.c_long),    # 36
                ("PhysicalMin", ctypes.c_long),   # 40
                ("PhysicalMax", ctypes.c_long)]   # 44 -> 48 total


def get_caps_all(h):
    ppd = ctypes.c_void_p()
    if not hid.HidD_GetPreparsedData(h, ctypes.byref(ppd)):
        return None
    try:
        caps = HIDP_VALUE_CAPS()  # reuse Caps struct size via simple alloc
        # use a smaller caps struct for HidP_GetCaps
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
        hc = HIDP_CAPS()
        hid.HidP_GetCaps(ppd, ctypes.byref(hc))
        result = {"caps": hc, "feature_buttons": [], "feature_values": []}
        # feature buttons
        n = hc.NumberFeatureButtonCaps
        if n:
            arr = (HIDP_BUTTON_CAPS * n)()
            cnt = wintypes.USHORT(n)
            if hid.HidP_GetButtonCaps(HidP_Feature, arr, ctypes.byref(cnt), ppd):
                result["feature_buttons"] = [arr[i] for i in range(cnt.value)]
        # feature values
        n = hc.NumberFeatureValueCaps
        if n:
            arr = (HIDP_VALUE_CAPS * n)()
            cnt = wintypes.USHORT(n)
            if hid.HidP_GetValueCaps(HidP_Feature, arr, ctypes.byref(cnt), ppd):
                result["feature_values"] = [arr[i] for i in range(cnt.value)]
        return result
    finally:
        hid.HidD_FreePreparsedData(ppd)


def main():
    paths = [d.device_path for d in pyhid.find_all_hid_devices()
             if d.vendor_id == VID and d.product_id == PID]
    print(f"collections: {len(paths)}")
    for p in paths:
        h = kernel32.CreateFileW(p, 0xC0000000 | 0x40000000, 3, None, 3, 0, None)
        if h in (INVALID_HANDLE, -1):
            print("open fail", kernel32.GetLastError())
            continue
        try:
            col = p.split("&col")[-1].split("#")[0] if "&col" in p.lower() else "MI00"
            info = get_caps_all(h)
            if not info:
                print(f"COL{col}: no preparsed")
                continue
            hc = info["caps"]
            print(f"\nCOL{col}: FEATmax={hc.FeatureReportByteLength} IN={hc.InputReportByteLength}")
            for b in info["feature_buttons"]:
                if b.UsageMax > b.UsageMin:
                    use = f"{b.UsageMin:02X}..{b.UsageMax:02X} (range)"
                else:
                    use = f"{b.UsageMin:02X}"
                print(f"  BUTTON fid={b.ReportID} up=0x{b.UsagePage:02X} usage={use} bitSz={b.BitField} cnt?")
            for v in info["feature_values"]:
                if v.UsageMax > v.UsageMin:
                    use = f"{v.UsageMin:02X}..{v.UsageMax:02X} (range)"
                else:
                    use = f"{v.UsageMin:02X}"
                print(f"  VALUE  fid={v.ReportID} up=0x{v.UsagePage:02X} usage={use} bitSz={v.BitSize} cnt={v.ReportCount}")
        finally:
            kernel32.CloseHandle(h)


if __name__ == "__main__":
    main()
