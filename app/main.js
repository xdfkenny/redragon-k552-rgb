const { app, BrowserWindow, ipcMain } = require("electron");
const path = require("path");
const fs = require("fs");

/* HID is Windows-only (koffi → hid.dll / setupapi.dll / kernel32.dll). Keep the
 * app launchable everywhere: on macOS/Linux the renderer falls back to its
 * built-in simulated device and the IPC handlers report a clean error. */
let hid = null;
let hidLoadError = "";
try {
  hid = require("./hid");
} catch (e) {
  hidLoadError = e && e.message ? e.message : String(e);
  console.warn("[k552] HID backend unavailable on " + process.platform + ":", hidLoadError);
}

function hidUnavailable() {
  return { ok: false, error: "HID backend unavailable on " + process.platform + (hidLoadError ? " (" + hidLoadError + ")" : "") };
}

const VID = 0x258a, PID = 0x002a;

ipcMain.on("dbg", (e, msg) => {
  try { fs.appendFileSync(path.join(__dirname, "dbg.log"), msg + "\n"); } catch {}
});

ipcMain.handle("hid:connect", () => {
  if (!hid) return hidUnavailable();
  try {
    const cols = hid.openAll(VID, PID);
    return { ok: true, cols };
  } catch (e) {
    return { ok: false, error: e.message };
  }
});

ipcMain.handle("hid:readConfig", () => {
  if (!hid) return hidUnavailable();
  try { return { ok: true, data: Array.from(hid.getFeature("col06", 10, 42)) }; }
  catch (e) { return { ok: false, error: e.message }; }
});

ipcMain.handle("hid:writeConfig", (e, payload) => {
  if (!hid) return hidUnavailable();
  try { hid.setFeature("col06", 10, payload); return { ok: true }; }
  catch (e) { return { ok: false, error: e.message }; }
});

ipcMain.handle("hid:readKeymap", () => {
  if (!hid) return hidUnavailable();
  try { return { ok: true, data: Array.from(hid.getFeature("col05", 9, 505)) }; }
  catch (e) { return { ok: false, error: e.message }; }
});

ipcMain.handle("hid:streamChunk", (e, chunk) => {
  if (!hid) return hidUnavailable();
  try { hid.setFeature("col07", 11, chunk); return { ok: true }; }
  catch (e) { return { ok: false, error: e.message }; }
});

function createWindow() {
  const win = new BrowserWindow({
    width: 1180,
    height: 900,
    minWidth: 760,
    minHeight: 620,
    title: "K552 Control",
    webPreferences: {
      contextIsolation: true,
      nodeIntegration: false,
      preload: path.join(__dirname, "preload.js"),
    },
    backgroundColor: "#080a11",
  });
  win.loadFile(path.join(__dirname, "index.html"));
}

app.whenReady().then(createWindow);
app.on("activate", () => {
  if (BrowserWindow.getAllWindows().length === 0) createWindow();
});
app.on("before-quit", () => { if (hid) hid.closeAll(); });
app.on("window-all-closed", () => app.quit());
