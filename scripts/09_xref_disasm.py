"""Locate LoadLibraryW('HidServ.dll')/GetProcAddress sites in K552Control.exe
and disassemble surrounding code to recover the protocol packet builder."""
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


def off2va(off):
    for s, e, r, n in sections:
        if r <= off < r + (e - s):
            return s + (off - r)
    return None


def va2off(va):
    for s, e, r, n in sections:
        if s <= va < e:
            return r + (va - s)
    return None


md = Cs(CS_ARCH_X86, CS_MODE_32)


def find_varefs(va):
    pat = struct.pack("<I", va)
    refs = []
    for s, e, r, n in sections:
        if n != ".text":
            continue
        blob = data[r:r + (e - s)]
        i = 0
        while True:
            j = blob.find(pat, i)
            if j < 0:
                break
            refs.append(s + j)
            i = j + 1
    return refs


def disasm_around(va, before=300, after=100):
    off = va2off(va)
    code = data[off - before:off + after]
    out = []
    for ins in md.disasm(code, va - before):
        out.append(f"  {ins.address:08X}  {ins.mnemonic} {ins.op_str}")
    return out


names = {}
for nm in ("RequestWriteOne", "RequestWrite", "RequestAsyncRead", "RequestStatusWrite",
           "RequestGetDeviceCount", "RequestStatusGet", "Init", "End", "Debug",
           "RequestSetFeature", "RequestGetFeature", "RequestStatusSetFeature"):
    offs = [m.start() for m in re.finditer(re.escape(nm.encode()), data)]
    names[nm] = offs

for nm, offs in names.items():
    print(nm, "file offsets:", offs[:6])
    for fo in offs[:3]:
        va = off2va(fo)
        if va is None:
            continue
        refs = find_varefs(va)
        print(f"  str VA {va:#x} -> code refs {[hex(r) for r in refs[:6]]}")
        for r in refs[:2]:
            print(f"  --- disasm around {r:#x}:")
            for line in disasm_around(r, 200, 80):
                print(line)
