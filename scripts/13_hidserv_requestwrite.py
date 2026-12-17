"""Disassemble HidServ.dll exported functions (RequestWrite, RequestWriteOne,
RequestGetFeature, Init) to recover the full frame format: header bytes,
report IDs, checksum placement."""
import pefile
from capstone import Cs, CS_ARCH_X86, CS_MODE_32

FN = r"D:\keyboard reverse\downloads\k552control\K552 Control\HidServ.dll"
pe = pefile.PE(FN)
data = open(FN, "rb").read()
ib = pe.OPTIONAL_HEADER.ImageBase
md = Cs(CS_ARCH_X86, CS_MODE_32)

exports = {e.name.decode(): e.address + ib for e in pe.DIRECTORY_ENTRY_EXPORT.symbols if e.name}
for name in ("Init", "RequestWrite", "RequestWriteOne", "RequestGetFeature",
             "RequestAsyncRead", "RequestGetDeviceCount", "End"):
    va = exports.get(name)
    if va is None:
        continue
    print(f"\n{'='*30} {name} @ {va:#x}")
    rva = va - ib
    off = pe.get_offset_from_rva(rva)
    for ins in md.disasm(data[off:off + 400], va):
        print(f"  {ins.address:08X}  {ins.mnemonic} {ins.op_str}")
