"use strict";
const { app, BrowserWindow, Menu, session, dialog } = require("electron");
const path = require("node:path");
const { readServer, allowedNavigation, partitionFor } = require("./policy.cjs");

app.setName("PTBiz");
app.enableSandbox();
let origin;
let primary;
let partition;

function preferences() {
  return {
    partition,
    nodeIntegration: false,
    nodeIntegrationInWorker: false,
    nodeIntegrationInSubFrames: false,
    contextIsolation: true,
    sandbox: true,
    webSecurity: true,
    allowRunningInsecureContent: false,
    webviewTag: false,
  };
}

function configureWindow(win, preview = false) {
  const wc = win.webContents;
  function guard(event, legacyUrl) {
    const url = typeof event.url === "string" ? event.url : legacyUrl;
    if (!allowedNavigation(url, origin, preview)) event.preventDefault();
  }
  wc.on("will-navigate", guard);
  wc.on("will-redirect", guard);
  wc.on("will-attach-webview", (event) => event.preventDefault());
  wc.setWindowOpenHandler(({ url }) => {
    if (preview || !allowedNavigation(url, origin, true)) return { action: "deny" };
    return {
      action: "allow",
      overrideBrowserWindowOptions: {
        title: "PTBiz – Document Preview",
        width: 1000,
        height: 800,
        webPreferences: preferences(),
      },
    };
  });
  wc.on("did-create-window", (child) => configureWindow(child, true));
  // Do not override certificate validation. Chromium's normal trust store applies.
}

function home() {
  if (!primary || primary.isDestroyed()) return;
  primary.loadURL(origin).catch(() => {
    if (!primary || primary.isDestroyed()) return;
    dialog.showMessageBox(primary, {
      type: "error",
      title: "PTBiz cannot connect",
      message: "Check that the PTBiz server is running and its HTTPS certificate is trusted.",
      detail: origin + "\nChoose File > Reconnect after resolving the problem.",
    }).catch(() => {});
  });
}

const lock = app.requestSingleInstanceLock();
if (!lock) {
  app.quit();
} else {
  app.on("second-instance", () => {
    if (primary && !primary.isDestroyed()) {
      if (primary.isMinimized()) primary.restore();
      primary.focus();
    }
  });
  app.whenReady().then(() => {
    try {
      const base = app.isPackaged ? path.dirname(process.execPath) : __dirname;
      origin = readServer(path.join(base, "server.json"));
      partition = partitionFor(origin);
      const ses = session.fromPartition(partition);
      ses.setPermissionRequestHandler((_wc, _permission, callback) => callback(false));
      ses.setPermissionCheckHandler(() => false);
      Menu.setApplicationMenu(Menu.buildFromTemplate([
        { label: "File", submenu: [
          { label: "Reconnect", accelerator: "Ctrl+Shift+R", click: home },
          { role: "quit", label: "Exit" },
        ] },
        { label: "Edit", submenu: [
          { role: "undo" }, { role: "redo" }, { type: "separator" },
          { role: "cut" }, { role: "copy" }, { role: "paste" }, { role: "selectAll" },
        ] },
        { label: "View", submenu: [
          { role: "reload" }, { role: "resetZoom" }, { role: "zoomIn" }, { role: "zoomOut" },
          { role: "togglefullscreen" },
        ] },
        { label: "Help", submenu: [{
          label: "Server information",
          click: () => dialog.showMessageBox({
            title: "PTBiz", message: "Connected server configuration",
            detail: origin + "\nDesktop version " + app.getVersion(),
          }).catch(() => {}),
        }] },
      ]));
      primary = new BrowserWindow({
        title: "PTBiz", width: 1360, height: 900, minWidth: 900, minHeight: 600,
        backgroundColor: "#ffffff", webPreferences: preferences(),
      });
      configureWindow(primary);
      primary.on("closed", () => { primary = null; app.quit(); });
      home();
    } catch (error) {
      dialog.showErrorBox("PTBiz configuration error", error.message);
      app.quit();
    }
  });
}
app.on("window-all-closed", () => app.quit());
