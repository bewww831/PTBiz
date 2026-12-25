"use strict";
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { addWindowIcon } = require("./build-branded.cjs");

test("only exact expected BrowserWindow markers are enhanced", () => {
  const source = 'title: "PTBiz – Document Preview",\ntitle: "PTBiz", width: 1360,';
  const result = addWindowIcon(source);
  assert.equal(result.split('icon: path.join(__dirname, "ptbiz.ico"),').length, 3);
  assert.equal(result.replaceAll('icon: path.join(__dirname, "ptbiz.ico"),\n        ', ''), source);
});
test("unknown desktop version rejected", () => {
  assert.throws(() => addWindowIcon("unknown"), /Unsupported/);
});
