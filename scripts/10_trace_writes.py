"""Map HidServ API pointer globals and disassemble every indirect call site
to RequestWriteOne / RequestWrite / RequestSetFeature."""
import pefile
import struct
import re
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


def read_cstr(va, maxlen=64):
    off = va2off(va)
    if off is None:
        return None
    end = data.find(b"\x00", off, off + maxlen)
    return data[off:end].decode("ascii", "replace")


# string VAs seen in the resolution loop and their pointer globals
STR_GLOBALS = {
    0x6526b0: 0x6ee43c, 0x6526a8: 0x6ee440, 0x6526a0: 0x6ee444, 0x65269c: 0x6ee448,
    0x652684: 0x6ee44c, 0x65266c: 0x6ee450, 0x652654: 0x6ee454, 0x652644: 0x6ee458,
    0x652634: 0x6ee45c, 0x652620: 0x6ee460, 0x65260c: 0x6ee464, 0x6525f8: 0x6ee468,
    0x6525e0: 0x6ee46c,
}

print("API -> global:")
for sva, gva in STR_GLOBALS.items():
    print(f"  {gva:#x} = {read_cstr(sva)!r}")

md = Cs(CS_ARCH_X86, CS_MODE_32)

text_secs = [(s, e, r, n) for s, e, r, n in sections if n == ".text"]


def find_ff15_refs(addr):
    pat = b"\xff\x15" + struct.pack("<I", addr)
    refs = []
    for s, e, r, _n in text_secs:
        blob = data[r:r + (e - s)]
        i = 0
        while True:
            j = blob.find(pat, i)
            if j < 0:
                break
            refs.append(s + j)
            i = j + 1
    return refs


def disasm_around(va, before=350, after=60):
    off = va2off(va)
    code = data[off - before:off + after]
    return list(md.disasm(code, va - before))


target_globals = [0x6ee45c, 0x6ee460]  # RequestWriteOne, RequestWrite
for g in target_globals:
    name = read_cstr({v: k for k, v in STR_GLOBALS.items()}.get(g, 0)) or f"global_{g:x}"
    refs = find_ff15_refs(g)
    print(f"\n{'='*30} calls to [{g:#x}] ({len(refs)} sites)")
    for r in refs[:6]:
        print(f"\n--- call site {r:#x}:")
        for ins in disasm_around(r):
            print(f"  {ins.address:08X}  {ins.mnemonic} {ins.op_str}")
