import { useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Check, Loader2, RefreshCw } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  createSalesReturn, getReturnAvailability, previewSalesReturn,
} from "@/services/salesReturn.service";
import { getApiErrorMessage } from "@/utils/apiError";
import type { ReturnCreate, ReturnPreview, ReturnRequest } from "@/types/salesReturn";
import { dateLabel, definitelyRejected, money, newRequestId, todayBangkok, validQuantity } from "./returnUtils";

const panel = "rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5";
const field = "min-h-9 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900";
const primary = "bg-[#163653] text-white hover:bg-[#20496D]";
type Pending = { payload: ReturnCreate; total: string };

function storageKey(invoiceId: string) {
  return `ptbiz-return-pending:${invoiceId}`;
}
function readPending(invoiceId: string): Pending | null {
  try {
    const raw = sessionStorage.getItem(storageKey(invoiceId));
    if (!raw) return null;
    const data = JSON.parse(raw) as Pending;
    if (data.payload.invoice_id !== invoiceId || !data.payload.request_id
        || !Array.isArray(data.payload.items) || typeof data.total !== "string") return null;
    return data;
  } catch {
    return null;
  }
}
function persist(invoiceId: string, pending: Pending | null) {
  try {
    if (pending) sessionStorage.setItem(storageKey(invoiceId), JSON.stringify(pending));
    else sessionStorage.removeItem(storageKey(invoiceId));
  } catch {
    // The in-memory lock still protects retries in the current form.
  }
}

export default function ReturnCreateForm({ invoiceId, onBack, onCreated }: {
  invoiceId: string; onBack: () => void; onCreated: (id: string) => void;
}) {
  const qc = useQueryClient();
  const lock = useRef(false);
  const [selected, setSelected] = useState<Record<string, string>>({});
  const [returnDate, setReturnDate] = useState(todayBangkok);
  const [reason, setReason] = useState("");
  const [notes, setNotes] = useState("");
  const [preview, setPreview] = useState<{ key: string; result: ReturnPreview } | null>(null);
  const [pending, setPending] = useState<Pending | null>(() => readPending(invoiceId));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const availability = useQuery({
    queryKey: ["sales-returns", "availability", invoiceId],
    queryFn: () => getReturnAvailability(invoiceId),
  });
  const invoice = availability.data;
  const rows = invoice?.items ?? [];
  const available = !!invoice && invoice.invoice_status === "issued";
  const selectedItems = rows.filter(item => item.invoice_item_id in selected);
  const payload: ReturnRequest = {
    invoice_id: invoiceId, return_date: returnDate,
    reason: reason.trim(), notes: notes.trim() || null,
    items: selectedItems.map(item => ({
      invoice_item_id: item.invoice_item_id,
      quantity: Number(selected[item.invoice_item_id]),
    })),
  };
  const key = JSON.stringify(payload);
  const valid = !!invoice && available && !!reason.trim() && !!returnDate
    && returnDate >= invoice.invoice_date && returnDate <= todayBangkok()
    && selectedItems.length > 0
    && selectedItems.every(item => validQuantity(selected[item.invoice_item_id], item.remaining_quantity));
  const currentPreview = valid && preview && preview.key === key ? preview.result : null;
  const frozen = busy || pending !== null;

  function selectItem(id: string, checked: boolean) {
    setSelected(old => {
      const next = { ...old };
      if (checked) next[id] = "1";
      else delete next[id];
      return next;
    });
    setError("");
  }

  async function calculate() {
    if (!valid || frozen || lock.current) return;
    lock.current = true; setBusy(true); setError(""); setPreview(null);
    try {
      const result = await previewSalesReturn(payload);
      setPreview({ key, result });
    } catch (err) {
      setError(getApiErrorMessage(err));
      void availability.refetch();
    } finally { lock.current = false; setBusy(false); }
  }

  async function submit(operation: Pending) {
    if (lock.current) return;
    lock.current = true; setBusy(true); setError("");
    setPending(operation); persist(invoiceId, operation);
    try {
      const result = await createSalesReturn(operation.payload);
      persist(invoiceId, null);
      setPending(null);
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["sales-returns"] }),
        qc.invalidateQueries({ queryKey: ["receivables"] }),
      ]);
      onCreated(result.id);
    } catch (err) {
      setError(getApiErrorMessage(err));
      if (definitelyRejected(err)) {
        persist(invoiceId, null);
        setPending(null);
        setPreview(null);
        void availability.refetch();
      }
    } finally { lock.current = false; setBusy(false); }
  }

  function confirm() {
    if (!currentPreview || frozen) return;
    if (!window.confirm(`Issue return credit of ฿${money(currentPreview.total_amount)}?`)) return;
    void submit({
      payload: { ...payload, request_id: newRequestId(), preview_token: currentPreview.preview_token },
      total: currentPreview.total_amount,
    });
  }

  return (
    <div className="space-y-4 text-slate-900">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Button variant="outline" disabled={busy || !!pending} onClick={onBack}><ArrowLeft className="h-4 w-4" /> Returns</Button>
        <h1 className="text-xl font-semibold text-[#163653]">Create return</h1>
      </div>
      {pending && (
        <section className="space-y-2 rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900">
          <p className="font-semibold">Pending confirmation · ฿{money(pending.total)}</p>
          <p>The previous request may already have succeeded. Retry the same request to retrieve or issue the return without duplication. Do not create a new return for these goods.</p>
          <Button disabled={busy} onClick={() => void submit(pending)}>{busy ? "Confirming..." : "Retry same confirmation"}</Button>
        </section>
      )}
      {availability.isError ? (
        <div className={panel} role="alert">
          <p className="text-red-700">{getApiErrorMessage(availability.error)}</p>
          <Button variant="outline" onClick={() => void availability.refetch()}>Retry loading invoice</Button>
        </div>
      ) : !invoice ? <p className={panel}>Loading invoice...</p> : (
        <>
          <section className={panel}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div><h2 className="text-lg font-semibold text-[#163653]">{invoice.invoice_number}</h2><p className="text-sm">{invoice.customer_name}</p><p className="text-xs text-slate-500">Issued {dateLabel(invoice.invoice_date)}</p></div>
              <Button variant="outline" disabled={frozen || availability.isFetching} onClick={() => { setPreview(null); void availability.refetch(); }}><RefreshCw className="h-4 w-4" /> Refresh quantities</Button>
            </div>
            <div className="mt-4 grid gap-3 sm:grid-cols-3">
              <div className="rounded-lg bg-slate-50 p-3"><p className="text-xs text-slate-500">Original invoice</p><strong>฿{money(invoice.original_total_amount)}</strong></div>
              <div className="rounded-lg bg-slate-50 p-3"><p className="text-xs text-slate-500">Existing return credits</p><strong>฿{money(invoice.total_returned_amount)}</strong></div>
              <div className="rounded-lg bg-slate-100 p-3"><p className="text-xs text-slate-500">Adjusted value before payments</p><strong>฿{money(invoice.adjusted_invoice_amount)}</strong></div>
            </div>
            {!available && <p className="mt-3 text-sm text-red-700">A cancelled invoice cannot be returned.</p>}
          </section>

          <fieldset disabled={frozen || !available} className="min-w-0 space-y-4">
            <section className={panel}>
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <h2 className="font-semibold text-[#163653]">Select invoice items</h2>
                <div className="flex flex-wrap gap-2">
                  <Button type="button" size="sm" variant="outline" onClick={() => setSelected(Object.fromEntries(rows.filter(i => i.remaining_quantity > 0).map(i => [i.invoice_item_id, String(i.remaining_quantity)])))}>Return all remaining</Button>
                  <Button type="button" size="sm" variant="outline" onClick={() => setSelected({})}>Clear selection</Button>
                </div>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[760px] text-left text-sm">
                  <thead className="bg-slate-50 text-xs text-slate-600"><tr><th className="p-2">Select</th><th className="p-2">Item / Unit</th><th className="p-2 text-right">Purchased</th><th className="p-2 text-right">Returned</th><th className="p-2 text-right">Available</th><th className="p-2 text-right">Unit price (฿)</th><th className="p-2">Return qty</th></tr></thead>
                  <tbody>{rows.map(item => {
                    const id = item.invoice_item_id;
                    const checked = id in selected;
                    const invalid = checked && !validQuantity(selected[id], item.remaining_quantity);
                    return <tr key={id} className={`border-b border-slate-100 ${checked ? "bg-blue-50/50" : ""}`}>
                      <td className="p-2"><input type="checkbox" aria-label={`Return ${item.item_name}, line ${item.original_line_number}`} className="h-4 w-4 accent-[#163653]" checked={checked} disabled={item.remaining_quantity === 0 && !checked} onChange={e => selectItem(id, e.target.checked)}/></td>
                      <td className="p-2"><p className="font-medium">{item.item_name}</p><p className="text-xs text-slate-500">{item.item_code ?? "Manual service"} · {item.unit_name}{item.packaging_code ? ` · ${item.packaging_code}` : ""}</p></td>
                      <td className="p-2 text-right">{item.original_quantity.toLocaleString()}</td>
                      <td className="p-2 text-right">{item.returned_quantity.toLocaleString()}</td>
                      <td className="p-2 text-right font-medium">{item.remaining_quantity.toLocaleString()}</td>
                      <td className="p-2 text-right tabular-nums">{money(item.unit_price)}</td>
                      <td className="p-2"><Input aria-label={`Return quantity for line ${item.original_line_number}`} aria-invalid={invalid} inputMode="numeric" type="text" className="w-24 bg-white" disabled={!checked} value={selected[id] ?? ""} onChange={e => setSelected(old => ({ ...old, [id]: e.target.value }))}/>{invalid && <p className="mt-1 text-xs text-red-700">1–{item.remaining_quantity}</p>}</td>
                    </tr>;
                  })}</tbody>
                </table>
              </div>
              {rows.every(i => i.remaining_quantity === 0) && <p className="mt-3 text-sm text-slate-600">All invoice items have already been returned.</p>}
            </section>
            <section className={panel}>
              <h2 className="mb-3 font-semibold text-[#163653]">Return information</h2>
              <div className="grid gap-3 sm:grid-cols-2">
                <label className="space-y-1 text-sm">Return date<Input type="date" min={invoice.invoice_date} max={todayBangkok()} value={returnDate} onChange={e => setReturnDate(e.target.value)}/></label>
                <label className="space-y-1 text-sm">Reason *<Input value={reason} maxLength={1000} placeholder="e.g. สินค้าชำรุด / ส่งสินค้าผิด" onChange={e => setReason(e.target.value)}/></label>
                <label className="space-y-1 text-sm sm:col-span-2">Notes<textarea className={field} rows={3} maxLength={5000} value={notes} onChange={e => setNotes(e.target.value)}/></label>
              </div>
            </section>
          </fieldset>
          <section className={panel}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="font-semibold text-[#163653]">Return preview</h2>
              <Button variant="outline" disabled={!valid || frozen || availability.isFetching} onClick={() => void calculate()}>{busy ? <Loader2 className="h-4 w-4 animate-spin"/> : null} Calculate / Preview</Button>
            </div>
            {currentPreview ? (
              <div className="mt-4 space-y-3">
                <div className="overflow-x-auto"><table className="w-full min-w-[560px] text-sm">
                  <thead className="bg-slate-50 text-xs text-slate-600"><tr><th className="p-2 text-left">Item</th><th className="p-2 text-right">Qty</th><th className="p-2 text-right">Subtotal</th><th className="p-2 text-right">Discount</th><th className="p-2 text-right">VAT</th><th className="p-2 text-right">Credit</th></tr></thead>
                  <tbody>{currentPreview.items.map(i => <tr key={i.invoice_item_id} className="border-b"><td className="p-2">{i.item_name}</td><td className="p-2 text-right">{i.quantity} {i.unit_name}</td><td className="p-2 text-right">{money(i.line_subtotal)}</td><td className="p-2 text-right">{money(i.allocated_discount)}</td><td className="p-2 text-right">{money(i.allocated_tax)}</td><td className="p-2 text-right font-medium">{money(i.line_total)}</td></tr>)}</tbody>
                </table></div>
                <dl className="ml-auto max-w-md space-y-2 text-sm">
                  <div className="flex justify-between"><dt>Returned subtotal</dt><dd>฿{money(currentPreview.subtotal)}</dd></div>
                  <div className="flex justify-between"><dt>Original allocated discount</dt><dd>−฿{money(currentPreview.discount_amount)}</dd></div>
                  <div className="flex justify-between"><dt>Original allocated VAT</dt><dd>฿{money(currentPreview.tax_amount)}</dd></div>
                  <div className="flex justify-between rounded-lg bg-slate-100 p-3 font-semibold text-[#163653]"><dt>Total return credit</dt><dd>฿{money(currentPreview.total_amount)}</dd></div>
                  <div className="flex justify-between"><dt>Adjusted invoice value before payments</dt><dd>฿{money(currentPreview.adjusted_invoice_amount_after)}</dd></div>
                </dl>
              </div>
            ) : <p className="mt-3 text-sm text-slate-500">Select valid quantities, enter a reason and calculate the original invoice credit.</p>}
            <div className="mt-4 flex justify-end"><Button className={primary} disabled={!currentPreview || frozen || availability.isFetching} onClick={confirm}><Check className="h-4 w-4"/> Confirm return</Button></div>
          </section>
        </>
      )}
      {error && <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">{error}</p>}
    </div>
  );
}
