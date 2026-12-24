import test from "node:test";
import assert from "node:assert/strict";
import {
  PENDING_BATCH_KEY, invoiceIds, selectionFilters, selectedSubtotal,
  validFilters, validDueDate, confirmationPayload, readPending,
  persistPending, clearPending,
} from "../src/features/billing/billingBatchWorkflow.ts";

const filters = {
  scope: "salesman", salesman_id: "rep", period_start: "2026-12-01",
  period_end: "2026-12-31", billing_date: "2026-12-24", include_older: true,
};
const preview = {
  filters, invoice_count: 2, preview_token: "a".repeat(64),
  groups: [{ customers: [{ invoices: [
    { invoice_id: "a", outstanding_amount: "9007199254740993.01" },
    { invoice_id: "b", outstanding_amount: "0.99" },
  ] }] }],
};
function storage() {
  const map = new Map();
  return {
    getItem: key => map.get(key) ?? null,
    setItem: (key, value) => map.set(key, value),
    removeItem: key => map.delete(key),
  };
}
function reviewed() {
  return { ...preview, filters: selectionFilters(preview, new Set(["a", "b"])) };
}

test("selection only includes IDs present in preview", () => {
  assert.deepEqual(invoiceIds(preview), ["a", "b"]);
  assert.deepEqual(selectionFilters(preview, new Set(["b", "missing"])).selected_invoice_ids, ["b"]);
});
test("selection subtotal is precise beyond JS safe integer", () => {
  assert.equal(selectedSubtotal(preview, new Set(["a", "b"])), "9007199254740994.00");
  assert.equal(selectedSubtotal(preview, new Set()), "0.00");
});
test("filter and due date validation", () => {
  assert.equal(validFilters(filters, "2026-12-24"), true);
  assert.equal(validFilters({ ...filters, salesman_id: null }, "2026-12-24"), false);
  assert.equal(validFilters({ ...filters, scope: "direct" }, "2026-12-24"), false);
  assert.equal(validFilters(filters, "2026-12-23"), false);
  assert.equal(validDueDate("2026-12-23", filters.billing_date), false);
  assert.equal(validDueDate("", filters.billing_date), true);
});
test("exact reviewed payload is required and preserved", () => {
  assert.throws(() => confirmationPayload(preview, "", "req"));
  const ready = reviewed();
  const payload = confirmationPayload(ready, "", "req");
  assert.deepEqual(payload, { filters: ready.filters, preview_token: ready.preview_token, request_id: "req", due_date: null });
  assert.throws(() => confirmationPayload({ ...ready, invoice_count: 0 }, "", "req"));
  assert.throws(() => confirmationPayload({ ...ready, filters: { ...filters, selected_invoice_ids: ["a", "c"] } }, "", "req"));
  assert.throws(() => confirmationPayload(ready, "2026-12-01", "req"));
});
test("pending request survives reload, only exact retry is allowed", () => {
  const store = storage();
  const payload = confirmationPayload(reviewed(), "", "req");
  persistPending(store, payload);
  assert.deepEqual(readPending(store), payload);
  persistPending(store, payload);
  assert.throws(() => persistPending(store, { ...payload, request_id: "other" }));
  clearPending(store, "other");
  assert.deepEqual(readPending(store), payload);
  clearPending(store, "req");
  assert.equal(readPending(store), null);
});
test("invalid saved data and unavailable storage fail closed", () => {
  const store = storage();
  store.setItem(PENDING_BATCH_KEY, "broken");
  assert.throws(() => readPending(store));
  assert.throws(() => persistPending(store, confirmationPayload(reviewed(), "", "req")));
  const unavailable = { ...storage(), setItem() { throw new Error("quota"); } };
  assert.throws(() => persistPending(unavailable, confirmationPayload(reviewed(), "", "req")));
});
