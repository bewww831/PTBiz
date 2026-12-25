"use strict";
const fs = require("node:fs");
const path = require("node:path");

const desktop = path.resolve(__dirname, "..");
const version = "1.0.1";

function addWindowIcon(source) {
  const markers = [
    'title: "PTBiz – Document Preview",',
    'title: "PTBiz", width: 1360,',
  ];
  for (const marker of markers) {
    if (source.split(marker).length !== 2) {
      throw new Error("Unsupported main.cjs layout. Stop rather than overwrite your app.");
    }
    source = source.replace(marker,
      'icon: path.join(__dirname, "ptbiz.ico"),\n        ' + marker);
  }
  return source;
}

async function build() {
  if (process.platform !== "win32" || process.arch !== "x64") {
    throw new Error("Run on x64 Windows.");
  }
  const { readServer } = require(path.join(desktop, "policy.cjs"));
  const pkg = JSON.parse(fs.readFileSync(path.join(desktop, "package.json"), "utf8"));
  const serverFile = path.join(desktop, "server.json");
  readServer(serverFile);
  if (pkg.name !== "ptbiz-desktop" || pkg.devDependencies?.electron !== "45.8.2") {
    throw new Error("Unexpected desktop baseline; verify before building.");
  }
  const icon = path.join(__dirname, "ptbiz.ico");
  if (!fs.existsSync(icon)) throw new Error("Generate ptbiz.ico first.");
  const dist = path.join(desktop, "dist");
  const destination = path.join(dist, "PTBiz-" + version + "-win-x64");
  if (fs.existsSync(destination)) throw new Error("Target exists. Move it aside before rebuilding.");
  const main = addWindowIcon(fs.readFileSync(path.join(desktop, "main.cjs"), "utf8"));
  const mod = await import("@electron/packager");
  const packager = mod.packager ?? mod.default;
  if (typeof packager !== "function") throw new Error("Electron Packager API unavailable.");
  fs.mkdirSync(dist, { recursive: true });
  const work = fs.mkdtempSync(path.join(dist, ".branding-"));
  try {
    const appDir = path.join(work, "app");
    fs.mkdirSync(appDir);
    fs.writeFileSync(path.join(appDir, "main.cjs"), main);
    fs.copyFileSync(path.join(desktop, "policy.cjs"), path.join(appDir, "policy.cjs"));
    fs.copyFileSync(icon, path.join(appDir, "ptbiz.ico"));
    fs.writeFileSync(path.join(appDir, "package.json"), JSON.stringify({
      name: "ptbiz-desktop", productName: "PTBiz", version,
      description: pkg.description, main: "main.cjs",
      author: "P.T. Plastic"
    }, null, 2));
    const results = await packager({
      dir: appDir, name: "PTBiz", executableName: "PTBiz",
      platform: "win32", arch: "x64", electronVersion: pkg.devDependencies.electron,
      out: path.join(work, "package"), icon, asar: false, prune: false,
      appVersion: version, buildVersion: version, overwrite: false,
      win32metadata: { CompanyName: "P.T. Plastic", ProductName: "PTBiz",
        FileDescription: "PTBiz Desktop", OriginalFilename: "PTBiz.exe" },
    });
    if (results.length !== 1) throw new Error("Unexpected package count.");
    const built = results[0];
    if (!fs.existsSync(path.join(built, "PTBiz.exe"))) throw new Error("Executable missing.");
    fs.copyFileSync(serverFile, path.join(built, "server.json"));
    fs.copyFileSync(icon, path.join(built, "ptbiz.ico"));
    fs.renameSync(built, destination);
    console.log("Built: " + path.join(destination, "PTBiz.exe"));
  } finally {
    // Only remove the unique directory created by this invocation.
    fs.rmSync(work, { recursive: true, force: true });
  }
}

module.exports = { addWindowIcon };
if (require.main === module) {
  build().catch(error => { console.error(error.message); process.exitCode = 1; });
}
