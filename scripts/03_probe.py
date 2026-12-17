"""Live HID probe of the Redragon K552 (258A:002A) vendor collections.

Phase 1 - READ ONLY: for each collection and report ID, call HidD_GetFeature
          and dump whatever comes back. Never writes anything.
Phase 2 - Write probe: send a valid EVision V2 READ_CAPABILITIES query
          (cmd 0x03, report ID 4, 64/65 bytes) via HidD_SetFeature and try
          to read the response. Read-only in effect: the command only asks
          the firmware to report its capability block.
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


def err_str(e):
    if e == 0:
        return "OK"
    if e == 87:
        return "ERROR_INVALID_PARAMETER (bad report id/size for this collection)"
    if e == 1:
        return "ERROR_INVALID_FUNCTION"
    if e == 1167:
        return "ERROR_DEVICE_NOT_CONNECTED"
    return f"err={e}"


def get_caps(h):
    ppd = ctypes.c_void_p()
    if not hid.HidD_GetPreparsedData(h, ctypes.byref(ppd)):
        return None
    caps = HIDP_CAPS()
    hid.HidP_GetCaps(ppd, ctypes.byref(caps))
    hid.HidD_FreePreparsedData(ppd)
    return caps


def phase1_reads(h, caps, label, out):
    """GetFeature sweep across report IDs 0..16."""
    maxlen = max(caps.FeatureReportByteLength, 8)
    results = {}
    for rid in range(0, 17):
        buf = ctypes.create_string_buffer(maxlen)
        buf[0] = bytes([rid])
        # buffer length = full maxlen (>= report size is accepted)
        ok = hid.HidD_GetFeature(h, buf, maxlen)
        e = kernel32.GetLastError()
        if ok:
            data = buf.raw[:maxlen]
            results[rid] = data
            if any(data):
                out.write(f"  FEATURE id={rid}: {data.hex(' ')}\n")
    return results


def evision_v2_packet(cmd, size=0, offset=0, data=b"", pkt_len=65):
    """EVision V2 packet: [0x04, chkLo, chkHi, cmd, size, offLo, offHi, status, data...]"""
    body = bytes([cmd, size, offset & 0xFF, (offset >> 8) & 0xFF, 0x00]) + data
    chk = sum(body) & 0xFFFF
    pkt = bytearray(pkt_len)
    pkt[0] = 0x04
    pkt[1] = chk & 0xFF
    pkt[2] = (chk >> 8) & 0xFF
    pkt[3:3 + len(body)] = body
    return bytes(pkt)


def phase2_evision_query(h, caps, label, out):
    """Try sending an EVision V2 READ_CAPABILITIES (cmd 0x03) query and read response."""
    tried = []
    for pkt_len in (65, 64):
        pkt = evision_v2_packet(0x03, 0, 0, b"", pkt_len)
        buf = ctypes.create_string_buffer(pkt, pkt_len)
        hid.HidD_SetFeature(h, buf, pkt_len)
        e = kernel32.GetLastError()
        ok = e == 0
        if not ok:
            tried.append(f"SetFeature({pkt_len}B) {err_str(e)}")
            continue
        tried.append(f"SetFeature({pkt_len}B) OK")
        # try to read response with several buffer sizes and report IDs
        for rid, blen in ((4, pkt_len), (4, caps.FeatureReportByteLength),
                          (4, 64), (4, 65)):
            rbuf = ctypes.create_string_buffer(blen)
            rbuf[0] = bytes([rid])
            okr = hid.HidD_GetFeature(h, rbuf, blen)
            if okr:
                data = rbuf.raw[:blen]
                if any(data):
                    out.write(f"  RESPONSE after {pkt_len}B query, GetFeature(id={rid},{blen}B): {data.hex(' ')}\n")
                    return True
        out.write(f"  (query sent, no response read)\n")
        return False
    out.write(f"  {label}: writes failed -> " + "; ".join(tried) + "\n")
    return False


def main():
    out_path = r"D:\keyboard reverse\docs\probe_results.txt"
    import os
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    paths = [d.device_path for d in pyhid.find_all_hid_devices()
             if d.vendor_id == VID and d.product_id == PID]
    with open(out_path, "w", encoding="utf-8") as out:
        for p in paths:
            h = kernel32.CreateFileW(p, GENERIC_READ | GENERIC_WRITE, 3, None, OPEN_EXISTING, 0, None)
            if h == INVALID_HANDLE or h == -1:
                continue
            try:
                caps = get_caps(h)
                col = p.split("&col")[-1].split("#")[0] if "&col" in p.lower() else "?"
                label = f"MI01/COL{col}" if "mi_01" in p.lower() else "MI00"
                if not col.isdigit():
                    label = "MI00 (boot kbd)"
                out.write(f"\n===== {label}  UP=0x{caps.UsagePage:02X} FEAT={caps.FeatureReportByteLength} =====\n")
                print(f"Probing {label} (feat max {caps.FeatureReportByteLength})")
                print(label, "reads:")
                r = phase1_reads(h, caps, label, out)
                for rid, data in r.items():
                    print(f"   id={rid}: {data[:16].hex(' ') or '(zeros)'}")
                if "mi_01" in p.lower():
                    print(label, "evision query:")
                    phase2_evision_query(h, caps, label, out)
            finally:
                kernel32.CloseHandle(h)
    print(f"Saved {out_path}")


if __name__ == "__main__":
    main()
