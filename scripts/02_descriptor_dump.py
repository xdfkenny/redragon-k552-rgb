"""Dump and fully decode the HID report descriptors of 258A:002A collections.

Uses HidD_GetPhysicalDescriptor (returns the raw report descriptor) and a
complete item-level decoder tracking global/local state, report IDs and
report sizes per report type. Output: report_descriptors.txt + stdout.
"""
import ctypes
from ctypes import wintypes
import pywinusb.hid as pyhid

hid = ctypes.WinDLL("hid")
kernel32 = ctypes.WinDLL("kernel32")

INVALID_HANDLE = wintypes.HANDLE(-1)
GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
OPEN_EXISTING = 3

VID, PID = 0x258A, 0x002A

# --- HID item tags ---
MAIN_INPUT = 0x80
MAIN_OUTPUT = 0x90
MAIN_FEATURE = 0xB0
MAIN_COLLECTION = 0xA0
MAIN_ENDCOLLECTION = 0xC0
GLOBAL_USAGE_PAGE = 0x04
GLOBAL_LOGICAL_MIN = 0x14
GLOBAL_LOGICAL_MAX = 0x24
GLOBAL_PHYS_MIN = 0x34
GLOBAL_PHYS_MAX = 0x44
GLOBAL_UNIT_EXP = 0x54
GLOBAL_UNIT = 0x64
GLOBAL_REPORT_SIZE = 0x74
GLOBAL_REPORT_ID = 0x84
GLOBAL_REPORT_COUNT = 0x94
GLOBAL_PUSH = 0xA4
GLOBAL_POP = 0xB4
LOCAL_USAGE = 0x08
LOCAL_USAGE_MIN = 0x18
LOCAL_USAGE_MAX = 0x28
LOCAL_DELIM = 0xA8

SIZE_OF_ITEM = {0: 0, 1: 1, 2: 2, 3: 4}


def decode_report_descriptor(rd, label, out):
    i = 0
    usage_page = 0
    report_id = 0
    rsize = 0
    rcount = 0
    depth = 0
    usage_stack = []
    last_usage = 0
    # report_id -> (bytes) per report type, only where declared
    reports = {MAIN_INPUT: {}, MAIN_OUTPUT: {}, MAIN_FEATURE: {}}
    out.write(f"\n===== {label} =====\n")
    out.write("RAW: " + rd.hex(" ") + "\n")
    out.write("--- items ---\n")

    pending_bits = {t: 0 for t in reports}

    def add_field(tag):
        nbits = rsize * rcount
        if nbits and tag in reports:
            reports[tag].setdefault(report_id, 0)
            reports[tag][report_id] += nbits

    while i < len(rd):
        item = rd[i]
        size = SIZE_OF_ITEM[item & 0x03]
        tag = item & 0xFC
        i += 1
        data = int.from_bytes(rd[i:i + size], "little", signed=(tag in
            (GLOBAL_LOGICAL_MIN, GLOBAL_LOGICAL_MAX, GLOBAL_PHYS_MIN, GLOBAL_PHYS_MAX, GLOBAL_UNIT_EXP)))
        i += size

        if tag == GLOBAL_USAGE_PAGE:
            usage_page = data
            out.write(f"  UsagePage 0x{data:02X}\n")
        elif tag == GLOBAL_REPORT_ID:
            report_id = data
            out.write(f"  ReportID {data}\n")
        elif tag == GLOBAL_REPORT_SIZE:
            rsize = data
            out.write(f"  ReportSize {data}\n")
        elif tag == GLOBAL_REPORT_COUNT:
            rcount = data
            out.write(f"  ReportCount {data}\n")
        elif tag == MAIN_COLLECTION:
            depth += 1
            out.write(f"  Collection(0x{data:02X}) depth={depth} usage_page=0x{usage_page:02X} usage=0x{last_usage:02X}\n")
        elif tag == MAIN_ENDCOLLECTION:
            depth -= 1
            out.write("  EndCollection\n")
        elif tag == MAIN_INPUT:
            add_field(MAIN_INPUT)
            out.write(f"  Input 0x{data:02X} ({rcount}x{rsize})\n")
        elif tag == MAIN_OUTPUT:
            add_field(MAIN_OUTPUT)
            out.write(f"  Output 0x{data:02X} ({rcount}x{rsize})\n")
        elif tag == MAIN_FEATURE:
            add_field(MAIN_FEATURE)
            out.write(f"  Feature 0x{data:02X} ({rcount}x{rsize})\n")
        elif tag == LOCAL_USAGE:
            last_usage = data
            out.write(f"  Usage 0x{data:02X}{'%02X' % 0 if False else ''} (page 0x{usage_page:02X})\n")
        elif tag in (LOCAL_USAGE_MIN, LOCAL_USAGE_MAX, LOCAL_DELIM):
            out.write(f"  Local item tag=0x{tag:02X} val=0x{data:02X}\n")
        elif tag in (GLOBAL_LOGICAL_MIN, GLOBAL_LOGICAL_MAX):
            out.write(f"  Logical min/max ... 0x{data & 0xFFFFFFFF:X}\n")
        elif tag in (GLOBAL_PUSH, GLOBAL_POP):
            out.write(f"  Push/Pop\n")
        else:
            out.write(f"  item tag=0x{tag:02X} val=0x{data:02X}\n")

    out.write("--- derived report table (bytes incl. report ID) ---\n")
    for tag, name in ((MAIN_INPUT, "INPUT"), (MAIN_OUTPUT, "OUTPUT"), (MAIN_FEATURE, "FEATURE")):
        for rid in sorted(reports[tag]):
            nbytes = (reports[tag][rid] + 7) // 8
            out.write(f"  {name} id={rid}: {nbytes} bytes\n")
    return reports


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


def get_physical_descriptor(h, maxlen=8192):
    """IOCTL_HID_GET_PHYSICAL_DESCRIPTOR is quirky; HidD_GetPhysicalDescriptor
    requires an 8-byte-ish header. Use the HidD API with a large buffer."""
    buf = ctypes.create_string_buffer(maxlen)
    # HidD_GetPhysicalDescriptor expects the buffer to start with a size field
    ctypes.cast(buf, ctypes.POINTER(ctypes.c_ulong))[0] = maxlen
    ok = hid.HidD_GetPhysicalDescriptor(h, buf, maxlen)
    if not ok:
        return None
    n = ctypes.cast(buf, ctypes.POINTER(ctypes.c_ulong))[0]
    if n > maxlen:
        return None
    return buf.raw[4:4 + n]  # skip the size header


def main():
    out_path = r"D:\keyboard reverse\docs\report_descriptors.txt"
    import os
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    paths = [d.device_path for d in pyhid.find_all_hid_devices()
             if d.vendor_id == VID and d.product_id == PID]
    with open(out_path, "w", encoding="utf-8") as out:
        for p in paths:
            h = kernel32.CreateFileW(p, GENERIC_READ | GENERIC_WRITE, 3, None, OPEN_EXISTING, 0, None)
            if h == INVALID_HANDLE or h == -1:
                err = kernel32.GetLastError()
                print(f"[open failed err={err}] {p}")
                continue
            try:
                ppd = ctypes.c_void_p()
                caps = None
                if hid.HidD_GetPreparsedData(h, ctypes.byref(ppd)):
                    caps = HIDP_CAPS()
                    hid.HidP_GetCaps(ppd, ctypes.byref(caps))
                    hid.HidD_FreePreparsedData(ppd)
                rd = get_physical_descriptor(h)
                label = p.split("&COL")[-1].split("#")[0] if "&COL" in p.upper() else p
                out.write(f"\nPATH: {p}\n")
                if caps:
                    out.write(f"CAPS: UP=0x{caps.UsagePage:02X} U=0x{caps.Usage:02X} "
                              f"IN={caps.InputReportByteLength} OUT={caps.OutputReportByteLength} "
                              f"FEAT={caps.FeatureReportByteLength}\n")
                if rd:
                    print(f"COL {label}: descriptor {len(rd)} bytes")
                    decode_report_descriptor(rd, label, out)
                else:
                    out.write("(no physical descriptor)\n")
                    print(f"COL {label}: no descriptor")
            finally:
                kernel32.CloseHandle(h)
    print(f"\nSaved to {out_path}")


if __name__ == "__main__":
    main()
