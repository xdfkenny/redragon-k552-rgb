const { app, BrowserWindow, ipcMain } = require("electron");
const path = require("path");
const fs = require("fs");
const hid = require("./hid");

const VID = 0x258a, PID = 0x002a;

ipcMain.on("dbg", (e, msg) => {
  try { fs.appendFileSync(path.join(__dirname, "dbg.log"), msg + "\n"); } catch {}
});

ipcMain.handle("hid:connect", () => {
  try {
    const cols = hid.openAll(VID, PID);
    return { ok: true, cols };
  } catch (e) {
    return { ok: false, error: e.message };
  }
});

ipcMain.handle("hid:readConfig", () => {
  try { return { ok: true, data: Array.from(hid.getFeature("col06", 10, 42)) }; }
  catch (e) { return { ok: false, error: e.message }; }
});

ipcMain.handle("hid:writeConfig", (e, payload) => {
  try { hid.setFeature("col06", 10, payload); return { ok: true }; }
  catch (e) { return { ok: false, error: e.message }; }
});

ipcMain.handle("hid:readKeymap", () => {
  try { return { ok: true, data: Array.from(hid.getFeature("col05", 9, 505)) }; }
  catch (e) { return { ok: false, error: e.message }; }
});

ipcMain.handle("hid:streamChunk", (e, chunk) => {
  try { hid.setFeature("col07", 11, chunk); return { ok: true }; }
  catch (e) { return { ok: false, error: e.message }; }
});

function createWindow() {
  const win = new BrowserWindow({
    width: 1180,
    height: 860,
    title: "K552 Control",
    webPreferences: {
      contextIsolation: true,
      nodeIntegration: false,
      preload: path.join(__dirname, "preload.js"),
    },
    backgroundColor: "#14161c",
  });
  win.loadFile(path.join(__dirname, "index.html"));
}

app.whenReady().then(createWindow);
app.on("before-quit", () => hid.closeAll());
app.on("window-all-closed", () => app.quit());
