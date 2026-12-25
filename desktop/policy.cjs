"use strict";
const fs = require("node:fs");
const crypto = require("node:crypto");

function validateServerUrl(value) {
  if (typeof value !== "string" || value.trim() !== value) {
    throw new Error("serverUrl must be an HTTPS origin.");
  }
  const url = new URL(value);
  if (url.protocol !== "https:" || url.username || url.password ||
      url.pathname !== "/" || url.search || url.hash) {
    throw new Error("Use an HTTPS origin with no credentials, path, query or fragment.");
  }
  return url.origin;
}

function readServer(file) {
  return validateServerUrl(JSON.parse(fs.readFileSync(file, "utf8")).serverUrl);
}

function allowedNavigation(value, origin, preview = false) {
  if (preview && value === "about:blank") return true;
  try {
    const url = new URL(value);
    return !url.username && !url.password && url.origin === origin &&
      (url.protocol === "https:" || (preview && url.protocol === "blob:"));
  } catch {
    return false;
  }
}

function partitionFor(origin) {
  return "persist:ptbiz-" + crypto.createHash("sha256").update(origin).digest("hex");
}

module.exports = { validateServerUrl, readServer, allowedNavigation, partitionFor };
