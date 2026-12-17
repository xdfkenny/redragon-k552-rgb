"""Decode the 505-byte keymap report (COL05 / report 9)."""
import struct

raw = open(r"D:\keyboard reverse\docs\keymap_report9.bin", "rb").read()
payload = raw[1:]

NAMES = {0x04: "A", 0x05: "B", 0x06: "C", 0x07: "D", 0x08: "E", 0x09: "F",
         0x0a: "G", 0x0b: "H", 0x0c: "I", 0x0d: "J", 0x0e: "K", 0x0f: "L",
         0x10: "M", 0x11: "N", 0x12: "O", 0x13: "P", 0x14: "Q", 0x15: "R",
         0x16: "S", 0x17: "T", 0x18: "U", 0x19: "V", 0x1a: "W", 0x1b: "X",
         0x1c: "Y", 0x1d: "Z", 0x1e: "1", 0x1f: "2", 0x20: "3", 0x21: "4",
         0x22: "5", 0x23: "6", 0x24: "7", 0x25: "8", 0x26: "9", 0x27: "0",
         0x28: "Enter", 0x29: "Esc", 0x2a: "BS", 0x2b: "Tab", 0x2c: "Space",
         0x2d: "-", 0x2e: "=", 0x2f: "[", 0x30: "]", 0x31: "Bslash",
         0x32: "NonUS#", 0x33: ";", 0x34: "'", 0x35: "`", 0x36: ",", 0x37: ".",
         0x38: "/", 0x39: "Caps", 0x3a: "F1", 0x3b: "F2", 0x3c: "F3",
         0x3d: "F4", 0x3e: "F5", 0x3f: "F6", 0x40: "F7", 0x41: "F8",
         0x42: "F9", 0x43: "F10", 0x44: "F11", 0x45: "F12", 0x46: "PrtSc",
         0x47: "SLock", 0x48: "Pause", 0x49: "Ins", 0x4a: "Home", 0x4b: "PgUp",
         0x4c: "Del", 0x4d: "End", 0x4e: "PgDn", 0x4f: "R Arrow", 0x50: "L Arrow",
         0x51: "D Arrow", 0x52: "U Arrow", 0x64: "ISO-Bslash", 0x65: "Menu",
         0xb0: "??B0", 0x87: "??87"}

# find all bytes that are valid usage values
occ = [(i, b) for i, b in enumerate(payload) if b in NAMES]
print(f"total usage-like bytes: {len(occ)}")
print("offsets:", [o for o, b in occ])
deltas = [occ[k + 1][0] - occ[k][0] for k in range(len(occ) - 1)]
print("deltas:", deltas)

# hypothesis A: fixed stride-5 records [slot:1][usage:1][r,g,b or pad:3]
# offsets mod 5:
from collections import Counter
print("offset mod 5:", Counter(o % 5 for o, b in occ))
print("offset mod 4:", Counter(o % 4 for o, b in occ))

# hypothesis B: pairs (slot, usage) at stride 4: [pad][slot][usage][pad]
print("\nsequence in order:")
for o, b in occ:
    print(f"  off={o:3d} byte={b:02X} {NAMES[b]}  preceding_bytes={payload[max(0,o-3):o].hex(' ')}")
