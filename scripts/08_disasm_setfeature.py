"""Disassemble call sites to HidD_SetFeature in HidServ.dll / K552Control.exe
to reveal the packet construction the official software uses."""
import pefile
from capstone import Cs, CS_ARCH_X86, CS_MODE_32
import struct

FILES = [
    r"D:\keyboard reverse\downloads\k552control\K552 Control\HidServ.dll",
    r"D:\keyboard reverse\downloads\k552control\K552 Control\K552Control.exe",
]

TARGETS = ("HidD_SetFeature", "HidD_GetFeature", "HidP_InitializeReportForID")

for fn in FILES:
    pe = pefile.PE(fn)
    data = open(fn, "rb").read()
    ib = pe.OPTIONAL_HEADER.ImageBase
    md = Cs(CS_ARCH_X86, CS_MODE_32)

    # map import name -> IAT thunk VA
    thunk_vas = {}
    for entry in pe.DIRECTORY_ENTRY_IMPORT:
        for imp in entry.imports:
            if imp.name and imp.name.decode() in TARGETS:
                thunk_vas[imp.name.decode()] = imp.address  # absolute VA of IAT slot

    sections = [(s.VirtualAddress + ib, s.VirtualAddress + ib + s.Misc_VirtualSize,
                 s.PointerToRawData, s.Name.decode().strip('\x00')) for s in pe.sections]

    def va_to_off(va):
        for start, end, raw, name in sections:
            if start <= va < end:
                return raw + (va - start)
        return None

    print("=" * 20, fn)
    for name, tva in thunk_vas.items():
        # find FF 15 <tva> patterns in .text
        refs = []
        for start, end, raw, sname in sections:
            if sname != ".text":
                continue
            pat = b"\xff\x15" + struct.pack("<I", tva)
            for i, off in enumerate(range(raw, raw + (end - start))):
                pass
            idx = 0
            blob = data[raw:raw + (end - start)]
            while True:
                j = blob.find(pat, idx)
                if j < 0:
                    break
                refs.append(start + j)
                idx = j + 1
        print(f"\n--- {name}: IAT VA {tva:#x}, {len(refs)} call sites")
        for rva in refs[:8]:
            off = va_to_off(rva)
            code = data[max(0, off - 160):off + 16]
            print(f"\n== call site VA {rva:#x}:")
            for ins in md.disasm(code, rva - 160):
                mark = " <<<" if ins.address >= rva - 2 and ins.mnemonic == "call" else ""
                print(f"  {ins.address:08X}  {ins.mnemonic} {ins.op_str}{mark}")
