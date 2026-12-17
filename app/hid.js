/* Direct Windows HID access via koffi (FFI) — mirrors the validated ctypes RE scripts. */
const koffi = require("koffi");

/* Struct types MUST be defined before prototypes that reference them. */
const GUID = koffi.struct("GUID", {
  d1: "uint32", d2: "uint16", d3: "uint16", d4: "uint8[8]",
});
const SP_IFACE_DATA = koffi.struct("SP_IFACE_DATA", {
  cbSize: "uint32", guid: GUID, flags: "uint32", reserved: "uintptr_t",
});
const SP_DETAIL = koffi.struct("SP_DETAIL", {
  cbSize: "uint32", path: "uint16[1024]",
});

const kernel32 = koffi.load("kernel32.dll");
const setupapi = koffi.load("setupapi.dll");
const hidlib = koffi.load("hid.dll");

const GetLastError = kernel32.func("uint32 GetLastError()");
const CreateFileW = kernel32.func("intptr_t CreateFileW(const char16_t *path, uint32 access, uint32 share, void *sa, uint32 dispos, uint32 flags, void *tmpl)");
const CloseHandle = kernel32.func("bool CloseHandle(intptr_t h)");
const HidD_SetFeature = hidlib.func("bool HidD_SetFeature(intptr_t h, uint8_t *buf, uint32 len)");
const HidD_GetFeature = hidlib.func("bool HidD_GetFeature(intptr_t h, uint8_t *buf, uint32 len)");

const SetupDiGetClassDevsW = setupapi.func("intptr_t SetupDiGetClassDevsW(const GUID *guid, const uint16_t *enum_, void *hwnd, uint32 flags)");
const SetupDiEnumDeviceInterfaces = setupapi.func("bool SetupDiEnumDeviceInterfaces(intptr_t hset, void *devinfo, const GUID *guid, uint32 idx, SP_IFACE_DATA *out)");
const SetupDiGetDeviceInterfaceDetailW = setupapi.func("bool SetupDiGetDeviceInterfaceDetailW(intptr_t hset, const SP_IFACE_DATA *iface, SP_DETAIL *detail, uint32 detailLen, uint32 *needed, void *devinfo)");
const SetupDiDestroyDeviceInfoList = setupapi.func("bool SetupDiDestroyDeviceInfoList(intptr_t hset)");

const DIGCF_PRESENT = 0x2, DIGCF_DEVICEINTERFACE = 0x10;
const GENERIC_RW = 0xc0000000 | 0x40000000;
const HID_GUID = { d1: 0x4d1e55b2, d2: 0xf16f, d3: 0x11cf,
  d4: [0x88, 0xcb, 0x00, 0x11, 0x11, 0x00, 0x00, 0x30] };

const handles = new Map(); // "col06" -> handle

function enumVendorPaths(vid, pid) {
  // Registry-based enumeration: HKLM\...\Enum\HID holds every instance ever
  // seen; stale entries fail CreateFileW and are skipped by openAll.
  const { execSync } = require("child_process");
  const hex = (n) => n.toString(16).toUpperCase().padStart(4, "0");
  const needle = `VID_${hex(vid)}&PID_${hex(pid)}`.toLowerCase();
  const out = [];
  let raw = "";
  try {
    raw = execSync(`reg query "HKLM\\SYSTEM\\CurrentControlSet\\Enum\\HID" /s`, { encoding: "utf8", maxBuffer: 16 * 1024 * 1024 });
  } catch (e) { raw = e.stdout || ""; }
  for (let line of raw.split(/\r?\n/)) {
    line = line.trim();
    if (!line.toLowerCase().includes(needle)) continue;
    // HKEY_LOCAL_MACHINE\SYSTEM\CurrentControlSet\Enum\HID\VID_258A&PID_002A&MI_01&COL06\9&6175BF7&0&0000
    const m = line.match(/Enum\\HID\\(.+)$/i);
    if (!m) continue;
    const key = m[1]; // VID_258A&PID_002A&MI_01&COL06\9&6175BF7&0&0000
    const mm = key.match(/^VID_([0-9A-F]{4})&PID_([0-9A-F]{4})(?:&(MI_\d+))?(?:&(COL\d+))?\\(.+)$/i);
    if (!mm) continue;
    const v = mm[1].toLowerCase(), p = mm[2].toLowerCase();
    const mi = mm[3] ? "&" + mm[3].toLowerCase() : "";
    const colTag = mm[4] ? "&" + mm[4].toLowerCase() : "";
    const inst = mm[5].replace(/\\/g, "#").toLowerCase();
    const path = `\\\\?\\hid#vid_${v}&pid_${p}${mi}${colTag}#${inst}#{4d1e55b2-f16f-11cf-88cb-001111000030}`;
    out.push({ path, col: mm[4] ? mm[4].toLowerCase() : "col00" });
  }
  return out;
}

function openAll(vid, pid) {
  closeAll();
  const found = [];
  for (const e of enumVendorPaths(vid, pid)) {
    const h = CreateFileW(koffi.as(e.path, "const char16_t *"), GENERIC_RW, 3, null, 3, 0, null);
    if (h === -1n || h === 0n) continue;
    if (!handles.has(e.col)) handles.set(e.col, []);
    handles.get(e.col).push(h);
    found.push(e.col);
  }
  return found;
}

function closeAll() {
  for (const [, hs] of handles) for (const h of hs) CloseHandle(h);
  handles.clear();
}

function setFeature(col, rid, payload) {
  const hs = handles.get(col);
  if (!hs || !hs.length) throw new Error("collection not open: " + col);
  const len = payload.length + 1;
  const buf = new Uint8Array(len);
  buf[0] = rid;
  buf.set(payload, 1);
  let lastErr = null;
  for (const h of hs) {
    if (HidD_SetFeature(h, buf, len)) return;
    lastErr = "err " + GetLastError();
  }
  throw new Error("HidD_SetFeature failed on all handles (" + lastErr + ")");
}

function getFeature(col, rid, totalLen) {
  const hs = handles.get(col);
  if (!hs || !hs.length) throw new Error("collection not open: " + col);
  let lastErr = null;
  for (const h of hs) {
    const buf = new Uint8Array(totalLen);
    buf[0] = rid;
    if (HidD_GetFeature(h, buf, totalLen)) return buf;
    lastErr = "err " + GetLastError();
  }
  throw new Error("HidD_GetFeature failed on all handles (" + lastErr + ")");
}

module.exports = { openAll, closeAll, setFeature, getFeature };
