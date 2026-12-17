"""Full feature-report sweep of the K552 vendor collections.

1) Map every report ID that answers HidD_GetFeature (status even if zeros).
2) Try HidD_SetOutputReport with an EVision V2 READ_CAPABILITIES query
   (report id 4, 65 bytes) - read-only command, tests whether the firmware
   accepts raw SET_REPORT(Output) transfers.
3) After any successful write attempt, try reading the response back with
   HidD_GetInputReport / HidD_GetFeature.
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


def evision_v2_packet(cmd, size=0, offset=0, data=b""):
    body = bytes([cmd, size, offset & 0xFF, (offset >> 8) & 0xFF, 0x00]) + data
    chk = sum(body) & 0xFFFF
    pkt = bytearray(65)
    pkt[0] = 0x04
    pkt[1] = chk & 0xFF
    pkt[2] = (chk >> 8) & 0xFF
    pkt[3:3 + len(body)] = body
    return bytes(pkt)


def main():
    out = open(r"D:\keyboard reverse\docs\sweep_results.txt", "w", encoding="utf-8")
    paths = [d.device_path for d in pyhid.find_all_hid_devices()
             if d.vendor_id == VID and d.product_id == PID]
    for p in paths:
        h = kernel32.CreateFileW(p, GENERIC_READ | GENERIC_WRITE, 3, None, OPEN_EXISTING, 0, None)
        if h == INVALID_HANDLE or h == -1:
            continue
        try:
            ppd = ctypes.c_void_p()
            hid.HidD_GetPreparsedData(h, ctypes.byref(ppd))
            caps = HIDP_CAPS()
            hid.HidP_GetCaps(ppd, ctypes.byref(caps))
            hid.HidD_FreePreparsedData(ppd)
            if caps.FeatureReportByteLength == 0:
                continue
            col = "COL" + p.split("&col")[-1].split("#")[0]
            out.write(f"\n===== {col} FEATmax={caps.FeatureReportByteLength} =====\n")
            print(f"--- {col} ---")

            # Phase 1: full GetFeature sweep
            maxlen = max(caps.FeatureReportByteLength, 8)
            for rid in range(1, 21):
                buf = ctypes.create_string_buffer(maxlen)
                buf[0] = bytes([rid])
                ok = hid.HidD_GetFeature(h, buf, maxlen)
                e = kernel32.GetLastError()
                if ok:
                    out.write(f"  id={rid}: {buf.raw[:min(48, maxlen)].hex(' ')}\n")
                    print(f"  READ id={rid} OK: {buf.raw[:min(16, maxlen)].hex(' ')}")

            # Phase 2: SetOutputReport with EVision V2 query
            pkt = evision_v2_packet(0x03)  # READ_CAPABILITIES
            buf = ctypes.create_string_buffer(pkt, 65)
            ok = hid.HidD_SetOutputReport(h, buf, 65)
            e = kernel32.GetLastError()
            out.write(f"  SetOutputReport(id4,65B cmd03): {'OK' if ok else 'fail ' + str(e)}\n")
            print(f"  SetOutputReport: {'OK' if ok else 'fail ' + str(e)}")

            # Phase 3: try reading a response after the write
            if ok:
                for api, blen in (("GetInputReport", 65), ("GetInputReport", caps.FeatureReportByteLength),
                                  ("GetFeature", 65), ("GetFeature", caps.FeatureReportByteLength)):
                    rbuf = ctypes.create_string_buffer(blen)
                    rbuf[0] = bytes([4])
                    if api == "GetInputReport":
                        okr = hid.HidD_GetInputReport(h, rbuf, blen)
                    else:
                        okr = hid.HidD_GetFeature(h, rbuf, blen)
                    e = kernel32.GetLastError()
                    if okr and any(rbuf.raw[:blen]):
                        out.write(f"  RESPONSE {api}({blen}B): {rbuf.raw[:blen].hex(' ')}\n")
                        print(f"  RESPONSE {api}({blen}): {rbuf.raw[:32].hex(' ')}")
        finally:
            kernel32.CloseHandle(h)
    out.close()
    print("done -> docs/sweep_results.txt")


if __name__ == "__main__":
    main()
