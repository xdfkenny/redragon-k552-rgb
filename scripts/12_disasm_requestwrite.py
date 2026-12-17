"""Full disassembly of the RequestWrite caller functions (the RGB packet writers)."""
import pefile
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

for site, span_before, span_after in ((0x43ef47, 0x300, 0x60), (0x43f0b8, 0x300, 0x60)):
    off = va2off(site - span_before)
    print(f"\n{'='*30} around {site:#x}")
    for ins in md.disasm(data[off:off + span_before + span_after], site - span_before):
        print(f"  {ins.address:08X}  {ins.mnemonic} {ins.op_str}")
