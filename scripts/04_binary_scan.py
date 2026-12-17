"""Static scan of the official K552 software binaries: locate VID/PID literals
and extract protocol-relevant strings (device paths, HID hints)."""
import re
import sys

FILES = [
    r"D:\keyboard reverse\downloads\k552control\K552 Control\HidServ.dll",
    r"D:\keyboard reverse\downloads\k552control\K552 Control\K552Control.exe",
]

KEYS = ("feature", "258a", "002a", "report", "hid", "rgb", "light", "led", "device")

for fn in FILES:
    data = open(fn, "rb").read()
    print("=" * 10, fn, len(data))
    for pat, name in ((b"\x8a\x25\x00\x00", "VID 258A u32"),
                      (b"\x2a\x00\x00\x00", "002A u32"),
                      (b"\x8a\x25", "25 8A u16")):
        idxs = [m.start() for m in re.finditer(re.escape(pat), data)]
        print(f"  {name}: {len(idxs)} hits {idxs[:16]}")
    strs = re.findall(rb"[\x20-\x7e]{4,}", data)
    seen = set()
    count = 0
    for s in strs:
        low = s.lower()
        if any(k.encode() in low for k in KEYS) and s not in seen:
            seen.add(s)
            print("   S:", s.decode())
            count += 1
            if count > 40:
                break
