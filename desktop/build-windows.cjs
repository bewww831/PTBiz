"use strict";
const fs = require("node:fs");
const path = require("node:path");
const { readServer } = require("./policy.cjs");
const pkg = require("./package.json");

if (process.platform !== "win32" || process.arch !== "x64") {
  throw new Error("Build this package on x64 Windows.");
}
const source = path.join(__dirname, "node_modules", "electron", "dist");
const out = path.join(__dirname, "dist", "PTBiz-" + pkg.version + "-win-x64");
if (fs.existsSync(out)) throw new Error("Output already exists. Move it aside before rebuilding.");
readServer(path.join(__dirname, "server.json"));
if (!fs.existsSync(path.join(source, "electron.exe"))) {
  throw new Error("Electron binary missing. Run npm.cmd install first.");
}
fs.mkdirSync(path.dirname(out), { recursive: true });
fs.cpSync(source, out, { recursive: true, errorOnExist: true, force: false });
fs.renameSync(path.join(out, "electron.exe"), path.join(out, "PTBiz.exe"));
const wer = path.join(out, "electron_wer.dll");
if (fs.existsSync(wer)) fs.renameSync(wer, path.join(out, "PTBiz_wer.dll"));
const appPath = path.join(out, "resources", "app");
fs.mkdirSync(appPath, { recursive: true });
const { name, productName, version, description, main } = pkg;
fs.writeFileSync(path.join(appPath, "package.json"),
  JSON.stringify({ name, productName, version, description, main }, null, 2));
for (const file of ["main.cjs", "policy.cjs"]) {
  fs.copyFileSync(path.join(__dirname, file), path.join(appPath, file));
}
fs.copyFileSync(path.join(__dirname, "server.json"), path.join(out, "server.json"));
console.log("Built: " + path.join(out, "PTBiz.exe"));
console.log("Keep the entire folder together. No database or credentials are included.");
