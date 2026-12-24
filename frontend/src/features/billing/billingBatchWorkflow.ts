import type { BatchConfirm, BatchFilters, BatchPreview } from "@/types/billingBatch";

export const PENDING_BATCH_KEY = "ptbiz-billing-batch-pending-v1";

export function invoiceIds(preview: BatchPreview): string[] {
  return preview.groups.flatMap(group =>
    group.customers.flatMap(customer => customer.invoices.map(line => line.invoice_id)),
  );
}

export function selectionFilters(preview: BatchPreview, selected: Set<string>): BatchFilters {
  return { ...preview.filters, selected_invoice_ids: invoiceIds(preview).filter(id => selected.has(id)) };
}

/** Display estimate only; authoritative totals come from the reviewed server response. */
export function selectedSubtotal(preview: BatchPreview, selected: Set<string>): string {
  let cents = 0n;
  for (const group of preview.groups) for (const customer of group.customers) {
    for (const line of customer.invoices) {
      if (!selected.has(line.invoice_id)) continue;
      const match = /^(\d+)(?:\.(\d{1,2})0*)?$/.exec(line.outstanding_amount);
      if (!match) throw new Error("Invalid outstanding amount in billing preview.");
      cents += BigInt(match[1]) * 100n + BigInt((match[2] ?? "").padEnd(2, "0"));
    }
  }
  return (cents / 100n).toString() + "." + (cents % 100n).toString().padStart(2, "0");
}

export function validFilters(filters: BatchFilters, today: string) {
  return Boolean(filters.period_start && filters.period_end && filters.billing_date
    && filters.period_start <= filters.period_end && filters.period_start <= filters.billing_date
    && filters.billing_date <= today
    && (filters.scope === "salesman" ? filters.salesman_id : !filters.salesman_id));
}

export function validDueDate(due: string, billingDate: string) {
  return !due || due >= billingDate;
}

/** Always use the server-returned filters and token, never the editable form. */
export function confirmationPayload(preview: BatchPreview, due: string, requestId: string): BatchConfirm {
  if (!preview.invoice_count || !/^[a-f0-9]{64}$/.test(preview.preview_token)) throw new Error("A non-empty reviewed preview is required.");
  if (!validDueDate(due, preview.filters.billing_date)) throw new Error("Due date cannot precede billing date.");
  const selected = preview.filters.selected_invoice_ids;
  const actual = invoiceIds(preview);
  const selectedSet = new Set(selected ?? []);
  if (!selected || selected.length !== preview.invoice_count
    || actual.length !== selected.length || new Set(actual).size !== actual.length
    || actual.some(id => !selectedSet.has(id))) throw new Error("Review the exact invoice selection before confirming.");
  return { filters: preview.filters, preview_token: preview.preview_token,
    request_id: requestId, due_date: due || null };
}

export interface PendingStore {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
}

/** Fail closed on unreadable storage; do not silently discard the retry ID. */
export function readPending(store: PendingStore): BatchConfirm | null {
  const raw = store.getItem(PENDING_BATCH_KEY);
  if (raw === null) return null;
  const value = JSON.parse(raw) as BatchConfirm;
  if (!value || !value.filters || !Array.isArray(value.filters.selected_invoice_ids)
    || !value.filters.selected_invoice_ids.length
    || typeof value.request_id !== "string" || !/^[a-f0-9]{64}$/.test(value.preview_token)) {
    throw new Error("Stored billing request is invalid. Ask the administrator to verify the batch history.");
  }
  return value;
}

export function persistPending(store: PendingStore, payload: BatchConfirm) {
  const previous = readPending(store);
  if (previous && JSON.stringify(previous) !== JSON.stringify(payload)) {
    throw new Error("A previous billing request is unresolved. Reload and retry that request.");
  }
  store.setItem(PENDING_BATCH_KEY, JSON.stringify(payload));
}

export function clearPending(store: PendingStore, requestId: string) {
  if (readPending(store)?.request_id === requestId) store.removeItem(PENDING_BATCH_KEY);
}
