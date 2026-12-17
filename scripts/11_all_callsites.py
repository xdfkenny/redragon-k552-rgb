"""Trace all HidServ API indirect calls + dump the checksum table + full
RequestWriteOne caller."""
import pefile
import struct
from capstone import Cs, CS_ARCH_X86, CS_MODE_32

FN = r"D:\keyboard reverse\downloads\k552control\K552 Control\K552Control.exe"
pe = pefile.PE(FN)
data = open(FN, "rb").read()
ib = pe.OPTIONAL_HEADER.ImageBase
sections = [(s.VirtualAddress + ib, s.VirtualAddress + ib + s.Misc_VirtualSize,
             s.PointerToRawData, s.Name.decode().strip("\x00")) for s in pe.sections]


def va2off(va):
    for s, e, r, n in sections:
        if s <= va < e:
            return r + (va - s)
    return None


md = Cs(CS_ARCH_X86, CS_MODE_32)
text_secs = [(s, e, r) for s, e, r, n in sections if n == ".text"]

API_NAMES = {
    0x6ee43c: "?1", 0x6ee440: "Debug", 0x6ee444: "Init", 0x6ee448: "End",
    0x6ee44c: "RequestGetDeviceCount", 0x6ee450: "DeleteRequestFromUnitId",
    0x6ee454: "DeleteRequestFromHandle", 0x6ee458: "RequestWrite",
    0x6ee45c: "RequestWriteOne", 0x6ee460: "RequestStatusWrite",
    0x6ee464: "RequestStatusGet", 0x6ee468: "RequestAsyncRead",
    0x6ee46c: "RequestStatusSetFeature",
}


def find_ff15_refs(addr):
    pat = b"\xff\x15" + struct.pack("<I", addr)
    refs = []
    for s, e, r in text_secs:
        blob = data[r:r + (e - s)]
        i = 0
        while True:
            j = blob.find(pat, i)
            if j < 0:
                break
            refs.append(s + j)
            i = j + 1
    return refs


print("API call counts:")
sites = {}
for g, name in API_NAMES.items():
    refs = find_ff15_refs(g)
    sites[name] = refs
    print(f"  {name:26s} {g:#x}: {len(refs)} sites {[hex(r) for r in refs[:6]]}")

print("\nchecksum table at 0x655fa8:")
off = va2off(0x655fa8)
tbl = data[off:off + 256]
for row in range(16):
    print("  " + " ".join(f"{b:02x}" for b in tbl[row * 16:(row + 1) * 16]))

# full disasm of function containing 0x43575e (start after int3 padding ~0x4356DC)
print("\nRequestWriteOne caller function (0x4356DC..0x4357E0):")
off = va2off(0x4356DC)
for ins in md.disasm(data[off:off + 270], 0x4356DC):
    print(f"  {ins.address:08X}  {ins.mnemonic} {ins.op_str}")
