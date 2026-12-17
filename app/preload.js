const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("api", {
  connect: () => ipcRenderer.invoke("hid:connect"),
  readConfig: () => ipcRenderer.invoke("hid:readConfig"),
  writeConfig: (payload) => ipcRenderer.invoke("hid:writeConfig", payload),
  readKeymap: () => ipcRenderer.invoke("hid:readKeymap"),
  streamChunk: (chunk) => ipcRenderer.invoke("hid:streamChunk", chunk),
});

contextBridge.exposeInMainWorld("k552dbg", {
  write: (msg) => ipcRenderer.send("dbg", String(msg)),
});
