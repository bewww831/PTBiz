"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const { validateServerUrl, allowedNavigation, partitionFor } = require("./policy.cjs");
const origin = "https://ptbiz.test";

test("configured HTTPS origins are accepted and canonicalized", () => {
  assert.equal(validateServerUrl(origin), origin);
  assert.equal(validateServerUrl("https://PTBIZ.test/"), origin);
  assert.equal(validateServerUrl("https://office.example:8443"), "https://office.example:8443");
});
test("unsafe or ambiguous configuration is rejected", () => {
  for (const value of ["http://ptbiz.test", "file:///tmp", "https://user:pass@ptbiz.test",
    "https://ptbiz.test/api", "https://ptbiz.test/?x=1", "https://ptbiz.test/#fragment",
    " https://ptbiz.test", null, "javascript:alert(1)"]) {
    assert.throws(() => validateServerUrl(value));
  }
});
test("main navigation is limited to one HTTPS origin", () => {
  assert.equal(allowedNavigation(origin + "/invoices", origin), true);
  for (const url of ["https://ptbiz.test.evil.test", "http://ptbiz.test", "https://ptbiz.test:8443",
    "file:///C:/data", "data:text/html,hi", "about:blank", "blob:https://ptbiz.test/id",
    "https://user@ptbiz.test/", "https://evil.test/#https://ptbiz.test", undefined]) {
    assert.equal(allowedNavigation(url, origin), false);
  }
});
test("PDF popup can use about:blank and same-origin blobs only", () => {
  assert.equal(allowedNavigation("about:blank", origin, true), true);
  assert.equal(allowedNavigation("blob:https://ptbiz.test/id", origin, true), true);
  assert.equal(allowedNavigation("blob:https://other.test/id", origin, true), false);
  assert.equal(allowedNavigation("blob:http://ptbiz.test/id", origin, true), false);
});
test("sessions are isolated by server", () => {
  assert.equal(partitionFor(origin), partitionFor(origin));
  assert.notEqual(partitionFor(origin), partitionFor("https://office.example"));
  assert.match(partitionFor(origin), /^persist:ptbiz-[a-f0-9]{64}$/);
});
