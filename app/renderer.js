/* K552 Control — renderer (IPC → koffi HID layer in main process) */
const SLOTS = 126;
const PER = 42; // keys per stream chunk

const MODES = [
  { v: 1, name: "Pastel wave", sub: "soft moving gradient" },
  { v: 2, name: "Dark / off-type", sub: "factory default" },
  { v: 3, name: "Rainbow fixed", sub: "static per-key distribution" },
  { v: 4, name: "Rainbow cycle", sub: "spectrum sweep" },
  { v: 5, name: "Soft breathe", sub: "palette fade" },
  { v: 6, name: "Rainbow static 2", sub: "fixed palette" },
  { v: 7, name: "Reactive-ish", sub: "dark + decay trails" },
  { v: 8, name: "Rainbow bright", sub: "saturated palette" },
  { v: 0x14, name: "Custom (stored)", sub: "saved palette (empty unless saved by vendor tool)" },
];

/* Static visual layout: [usage|null, slotDefault, label, row, qcol, width] */
const LAYOUT = [
  [0x29, 6, "Esc", 0, 0, 4], [0x3a, 12, "F1", 0, 8, 4], [0x3b, 18, "F2", 0, 12, 4],
  [0x3c, 24, "F3", 0, 16, 4], [0x3d, 30, "F4", 0, 20, 4], [0x3e, 36, "F5", 0, 24, 4],
  [0x3f, 42, "F6", 0, 28, 4], [0x40, 48, "F7", 0, 32, 4], [0x41, 54, "F8", 0, 36, 4],
  [0x42, 60, "F9", 0, 40, 4], [0x43, 66, "F10", 0, 44, 4], [0x44, 72, "F11", 0, 48, 4],
  [0x45, 78, "F12", 0, 52, 4], [0x46, 84, "PSc", 0, 58, 4], [0x47, 90, "SLk", 0, 62, 4],
  [0x48, 96, "Pau", 0, 66, 4],

  [0x35, 1, "`", 1, 0, 4], [0x1e, 7, "1", 1, 4, 4], [0x1f, 13, "2", 1, 8, 4],
  [0x20, 19, "3", 1, 12, 4], [0x21, 25, "4", 1, 16, 4], [0x22, 31, "5", 1, 20, 4],
  [0x23, 37, "6", 1, 24, 4], [0x24, 43, "7", 1, 28, 4], [0x25, 49, "8", 1, 32, 4],
  [0x26, 55, "9", 1, 36, 4], [0x27, 61, "0", 1, 40, 4], [0x2d, 67, "-", 1, 44, 4],
  [0x2e, 73, "=", 1, 48, 4], [0x2a, 79, "BS", 1, 52, 4], [0x87, 70, "Han/Ro", 1, 56, 4],
  [0x49, 85, "Ins", 1, 60, 4], [0x4a, 91, "Home", 1, 64, 4], [0x4b, 97, "PgUp", 1, 68, 4],

  [0x2b, 2, "Tab", 2, 0, 6], [0x14, 8, "Q", 2, 6, 4], [0x1a, 14, "W", 2, 10, 4],
  [0x08, 20, "E", 2, 14, 4], [0x15, 26, "R", 2, 18, 4], [0x17, 32, "T", 2, 22, 4],
  [0x1c, 38, "Y", 2, 26, 4], [0x18, 44, "U", 2, 30, 4], [0x0c, 50, "I", 2, 34, 4],
  [0x12, 56, "O", 2, 38, 4], [0x13, 62, "P", 2, 42, 4], [0x2f, 68, "[", 2, 46, 4],
  [0x30, 74, "]", 2, 50, 4], [0x31, 80, "\\", 2, 54, 4], [0x4c, 86, "Del", 2, 62, 4],
  [0x4d, 92, "End", 2, 66, 4], [0x4e, 98, "PgDn", 2, 70, 4],

  [0x39, 3, "Caps", 3, 0, 7], [0x04, 9, "A", 3, 7, 4], [0x16, 15, "S", 3, 11, 4],
  [0x07, 21, "D", 3, 15, 4], [0x09, 27, "F", 3, 19, 4], [0x0a, 33, "G", 3, 23, 4],
  [0x0b, 39, "H", 3, 27, 4], [0x0d, 45, "J", 3, 31, 4], [0x0e, 51, "K", 3, 35, 4],
  [0x0f, 57, "L", 3, 39, 4], [0x33, 63, ";", 3, 43, 4], [0x34, 69, "'", 3, 47, 4],
  [0x28, 81, "Enter", 3, 51, 9],

  [null, 4, "LShift", 4, 0, 9], [0x1d, 10, "Z", 4, 9, 4], [0x1b, 16, "X", 4, 13, 4],
  [0x06, 22, "C", 4, 17, 4], [0x19, 28, "V", 4, 21, 4], [0x05, 34, "B", 4, 25, 4],
  [0x11, 40, "N", 4, 29, 4], [0x10, 46, "M", 4, 33, 4], [0x36, 52, ",", 4, 37, 4],
  [0x37, 58, ".", 4, 41, 4], [0x38, 64, "/", 4, 45, 4], [0xb0, 59, "Hanja", 4, 49, 4],
  [null, 76, "RShift", 4, 53, 11], [0x52, 94, "Up", 4, 68, 4],

  [null, 5, "LCtrl", 5, 0, 5], [null, 11, "LWin", 5, 5, 4], [null, 17, "LAlt", 5, 9, 4],
  [0x2c, 35, "Space", 5, 13, 20], [null, 53, "RAlt", 5, 33, 4], [null, 76, "Fn?", 5, 37, 4],
  [0x65, 65, "Menu", 5, 41, 4], [null, 77, "RCtrl", 5, 45, 5], [0x50, 89, "Left", 5, 62, 4],
  [0x51, 95, "Down", 5, 66, 4], [0x4f, 101, "Right", 5, 70, 4],
];

const $ = (id) => document.getElementById(id);
const dbg = (m) => window.k552dbg && window.k552dbg.write(m);
const log = (m) => { $("log").textContent = m; dbg(m); };
const status = (m, ok = false) => {
  $("status").textContent = m;
  $("status").className = "status" + (ok ? " ok" : "");
  dbg("status: " + m);
};

let slotColors = Array.from({ length: SLOTS }, () => "#000000");
let connected = false;

/* ---------- HID ---------- */
async function connect() {
  try {
    const r = await window.api.connect();
    if (!r.ok) { status("connect failed: " + r.error); return; }
    connected = r.cols.includes("col06");
    status(`connected — collections: ${r.cols.join(", ")}`, connected);
    if (!connected) return;
    await readConfigToUi();
    await loadKeymap();
    buildKeyboard();
  } catch (e) { status("connect error: " + e.message); }
}

async function readCfgBytes() {
  const r = await window.api.readConfig();
  if (!r.ok) throw new Error(r.error);
  return r.data;
}

async function sendCfg(mode, bri, spd, dir) {
  const payload = new Array(41).fill(0);
  payload[0] = mode; payload[1] = bri; payload[2] = spd; payload[3] = dir;
  const r = await window.api.writeConfig(payload);
  if (!r.ok) throw new Error(r.error);
}

async function applyFromUi() {
  const mode = Number($("modeGrid").dataset.mode ?? 2);
  try {
    await sendCfg(mode, Number($("brightness").value), Number($("speed").value), Number($("direction").value));
    const now = await readCfgBytes();
    log(`applied: mode 0x${now[1].toString(16)} bri ${now[2]} spd ${now[3]} dir ${now[4]}`);
  } catch (e) { log("apply failed: " + e.message); }
}

async function readConfigToUi() {
  try {
    const c = await readCfgBytes();
    const mode = c[1] === 0xff ? 2 : c[1];
    $("modeGrid").dataset.mode = mode;
    document.querySelectorAll("#modeGrid button").forEach((b) =>
      b.classList.toggle("active", Number(b.dataset.v) === c[1]));
    const bri = c[2] > 4 ? 4 : c[2];
    $("brightness").value = bri;
    $("briVal").textContent = bri;
    $("speed").value = c[3];
    $("spdVal").textContent = c[3];
    $("direction").value = c[4];
    log(`read: mode 0x${c[1].toString(16)} bri ${c[2]} spd ${c[3]} dir ${c[4]}`);
  } catch (e) { log("read failed: " + e.message); }
}

async function loadKeymap() {
  try {
    const r = await window.api.readKeymap();
    if (!r.ok) throw new Error(r.error);
    const bytes = r.data;
    const byUsage = {};
    for (let k = 0; k < SLOTS; k++) {
      const usage = bytes[2 + 4 * k];
      if (usage) byUsage[usage] = k;
    }
    for (const ent of LAYOUT) {
      if (ent[0] !== null && byUsage[ent[0]] !== undefined) ent[1] = byUsage[ent[0]];
    }
    buildKeyboard();
    log(`keymap loaded: ${Object.keys(byUsage).length} keys mapped`);
  } catch (e) { log("keymap read failed: " + e.message); }
}

/* ---------- painter ---------- */
async function streamColors() {
  const flat = [];
  for (let k = 0; k < SLOTS; k++) {
    const c = slotColors[k];
    flat.push(parseInt(c.slice(1, 3), 16), parseInt(c.slice(3, 5), 16), parseInt(c.slice(5, 7), 16));
  }
  try {
    for (let i = 0; i < 3; i++) {
      const r = await window.api.streamChunk(flat.slice(i * PER * 3, (i + 1) * PER * 3));
      if (!r.ok) throw new Error(r.error);
    }
    const bri = Number($("brightness").value);
    await sendCfg(0x14, bri, Number($("speed").value), Number($("direction").value));
    $("paintStatus").textContent = "streamed ✓ (note: this firmware revision stores but does not render streamed palettes)";
  } catch (e) { $("paintStatus").textContent = "stream failed: " + e.message; }
}

function paintSlot(slot, color) {
  if (slot === null || slot === undefined) return;
  slotColors[slot] = color;
  const cell = document.querySelector(`[data-slot="${slot}"]`);
  if (cell) { cell.style.background = color; cell.classList.add("lit"); }
}

function buildKeyboard() {
  const kb = $("keyboard");
  kb.innerHTML = "";
  const used = new Set();
  LAYOUT.forEach(([u, slot, label, r, c, w]) => {
    used.add(slot);
    const el = document.createElement("div");
    el.className = "key";
    el.dataset.slot = slot;
    el.style.gridRow = r + 1;
    el.style.gridColumn = `${c + 1} / span ${w}`;
    el.textContent = label;
    el.title = `slot ${slot}${u ? " · usage 0x" + u.toString(16).padStart(2, "0") : ""}`;
    el.onclick = () => paintSlot(slot, $("brush").value);
    kb.appendChild(el);
  });
  const extra = $("extraSlots");
  extra.innerHTML = "";
  for (let k = 0; k < SLOTS; k++) {
    if (used.has(k)) continue;
    const el = document.createElement("div");
    el.className = "extra";
    el.dataset.slot = k;
    el.textContent = "s" + k;
    el.title = `slot ${k} (unmapped)`;
    el.onclick = () => paintSlot(k, $("brush").value);
    extra.appendChild(el);
  }
}

/* ---------- UI wiring ---------- */
function buildModeButtons() {
  const grid = $("modeGrid");
  grid.dataset.mode = 2;
  for (const m of MODES) {
    const b = document.createElement("button");
    b.dataset.v = m.v;
    b.innerHTML = `${m.name}<small>0x${m.v.toString(16)} · ${m.sub}</small>`;
    b.onclick = async () => {
      grid.dataset.mode = m.v;
      document.querySelectorAll("#modeGrid button").forEach((x) => x.classList.remove("active"));
      b.classList.add("active");
      await applyFromUi();
    };
    grid.appendChild(b);
  }
}

window.addEventListener("DOMContentLoaded", () => {
  buildModeButtons();
  buildKeyboard();
  $("connectBtn").onclick = connect;
  $("brightness").oninput = () => { $("briVal").textContent = $("brightness").value; };
  $("brightness").onchange = applyFromUi;
  $("speed").oninput = () => { $("spdVal").textContent = $("speed").value; };
  $("speed").onchange = applyFromUi;
  $("direction").onchange = applyFromUi;
  document.querySelectorAll(".quick").forEach((b) => {
    b.onclick = async () => {
      const act = b.dataset.act;
      try {
        if (act === "off") await sendCfg(6, 0, 3, 3);
        if (act === "factory") await sendCfg(2, 1, 3, 3);
        if (act === "refresh") await readConfigToUi();
        log("quick action: " + act);
      } catch (e) { log("action failed: " + e.message); }
    };
  });
  $("fillAll").onclick = () => { for (let k = 0; k < SLOTS; k++) paintSlot(k, $("brush").value); };
  $("clearAll").onclick = () => { for (let k = 0; k < SLOTS; k++) paintSlot(k, "#000000"); };
  $("sendBtn").onclick = streamColors;
});
