import { useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { previewBillingPayment } from "@/services/billing.service";
import type { BillingFull, BillingOperation } from "@/types/billing";
import type { PaymentMethod, PaymentPreview, PaymentRequest, Receivable } from "@/types/payment";
import { getApiErrorMessage } from "@/utils/apiError";
import { dateLabel, money, newRequestId, todayBangkok } from "@/features/returns/returnUtils";
import { fromCents, toCents, withinMoneyLimit } from "@/features/payments/paymentMoney";
import { ErrorMessage } from "./BillingShared";
import { panel, field, primary } from "./billingUi";

export default function BillingStatementPaymentForm({ record, back, commit }: {
  record: BillingFull; back: () => void; commit: (operation: BillingOperation) => void;
}) {
  const rows = record.items.map(item => item.current_balance).filter((r): r is Receivable =>
    r !== null && r.invoice_status === "issued" && (toCents(r.outstanding_amount) ?? 0n) > 0n);
  const [amounts, setAmounts] = useState<Record<string, string>>({});
  const [date, setDate] = useState(todayBangkok);
  const [method, setMethod] = useState<PaymentMethod>("bank_transfer");
  const [reference, setReference] = useState("");
  const [notes, setNotes] = useState("");
  const [preview, setPreview] = useState<{ key: string; value: PaymentPreview } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const lock = useRef(false);
  const selected = rows.filter(r => r.invoice_id in amounts);
  const total = selected.reduce((sum, r) => sum + (toCents(amounts[r.invoice_id]) ?? 0n), 0n);
  const valid = record.status === "issued" && Boolean(date) && date <= todayBangkok()
    && selected.length > 0 && selected.length === Object.keys(amounts).length
    && withinMoneyLimit(total) && selected.every(r => {
      const amount = toCents(amounts[r.invoice_id]);
      const max = toCents(r.outstanding_amount);
      return amount !== null && amount > 0n && max !== null && amount <= max && date >= r.invoice_date;
    });
  const payload: PaymentRequest = {
    customer_id: record.customer_id, payment_date: date, payment_method: method,
    reference: reference.trim() || null, notes: notes.trim() || null,
    total_amount: fromCents(total),
    allocations: selected.map(r => ({ invoice_id: r.invoice_id, amount: fromCents(toCents(amounts[r.invoice_id]) ?? 0n) })),
  };
  const key = JSON.stringify(payload);
  const approved = valid && preview?.key === key ? preview.value : null;
  function toggle(r: Receivable, checked: boolean) {
    setAmounts(old => {
      const next = { ...old };
      if (checked) next[r.invoice_id] = r.outstanding_amount; else delete next[r.invoice_id];
      return next;
    });
    setPreview(null);
  }
  async function calculate() {
    if (!valid || lock.current) return;
    lock.current = true; setBusy(true); setError(""); setPreview(null);
    try { setPreview({ key, value: await previewBillingPayment(record.id, payload) }); }
    catch (err) { setError(getApiErrorMessage(err)); }
    finally { lock.current = false; setBusy(false); }
  }
  return <div className="space-y-4">
    <header className="flex flex-wrap justify-between gap-2"><div><h1 className="text-xl font-semibold text-[#163653]">Record payment / รับชำระเงิน</h1><p className="text-sm">{record.billing_statement_number} · {record.customer_snapshot.name}</p></div><Button variant="outline" disabled={busy} onClick={back}>Back</Button></header>
    <section className={panel}><div className="grid gap-3 sm:grid-cols-2">
      <label className="space-y-1 text-sm">Payment date<Input type="date" value={date} max={todayBangkok()} disabled={busy} onChange={e => setDate(e.target.value)}/></label>
      <label className="space-y-1 text-sm">Payment method<select className={field} value={method} disabled={busy} onChange={e => setMethod(e.target.value as PaymentMethod)}><option value="bank_transfer">Bank transfer / เงินโอน</option><option value="cash">Cash / เงินสด</option><option value="cheque">Cleared cheque / เช็ค</option><option value="other">Other / อื่น ๆ</option></select></label>
      <label className="space-y-1 text-sm">Reference<Input value={reference} maxLength={255} disabled={busy} onChange={e => setReference(e.target.value)}/></label>
      <label className="space-y-1 text-sm">Notes<Input value={notes} maxLength={5000} disabled={busy} onChange={e => setNotes(e.target.value)}/></label>
    </div></section>
    <section className={panel}><div className="mb-3 flex flex-wrap justify-between gap-2"><h2 className="font-semibold text-[#163653]">Allocate received payment</h2><div className="flex gap-2"><Button variant="outline" size="sm" disabled={busy} onClick={() => { setAmounts(Object.fromEntries(rows.map(r => [r.invoice_id, r.outstanding_amount]))); setPreview(null); }}>Select all</Button><Button variant="outline" size="sm" disabled={busy} onClick={() => { setAmounts({}); setPreview(null); }}>Deselect all</Button></div></div>
    <div className="overflow-x-auto"><table className="w-full min-w-[580px] text-left text-sm"><thead className="bg-slate-50"><tr><th className="p-2">Select</th><th className="p-2">Invoice</th><th className="p-2">Due date</th><th className="p-2 text-right">Outstanding</th><th className="p-2">Payment (฿)</th></tr></thead><tbody>
    {rows.map(r => <tr key={r.invoice_id} className="border-b"><td className="p-2"><input type="checkbox" aria-label={"Select " + r.invoice_number} checked={r.invoice_id in amounts} disabled={busy} onChange={e => toggle(r, e.target.checked)}/></td><td className="p-2">{r.invoice_number}</td><td className="p-2">{dateLabel(r.due_date)}</td><td className="p-2 text-right">{money(r.outstanding_amount)}</td><td className="p-2"><Input className="w-36" inputMode="decimal" aria-label={"Amount for " + r.invoice_number} value={amounts[r.invoice_id] ?? ""} disabled={busy || !(r.invoice_id in amounts)} onChange={e => setAmounts(old => ({ ...old, [r.invoice_id]: e.target.value }))}/></td></tr>)}
    {!rows.length && <tr><td colSpan={5} className="p-4 text-slate-500">Nothing outstanding.</td></tr>}</tbody></table></div>
    <div className="mt-3 flex justify-between rounded-lg bg-slate-50 p-3"><span>Total payment</span><strong>฿{money(fromCents(total))}</strong></div>
    {!valid && <p className="mt-2 text-sm text-slate-600">Select invoices and enter positive payments no greater than their current balances. Use a valid payment date.</p>}
    <div className="mt-3 flex justify-end"><Button variant="outline" disabled={!valid || busy} onClick={() => void calculate()}>{busy ? "Working..." : "Preview payment"}</Button></div></section>
    {approved && <section className={panel}><h2 className="mb-3 font-semibold text-[#163653]">Payment preview</h2><div className="overflow-x-auto"><table className="w-full min-w-[500px] text-sm"><thead className="bg-slate-50"><tr><th className="p-2 text-left">Invoice</th><th className="p-2 text-right">Before</th><th className="p-2 text-right">Payment</th><th className="p-2 text-right">After</th></tr></thead><tbody>{approved.allocations.map(r => <tr className="border-b" key={r.invoice_id}><td className="p-2">{r.invoice_number}</td><td className="p-2 text-right">{money(r.outstanding_before)}</td><td className="p-2 text-right">{money(r.amount)}</td><td className="p-2 text-right">{money(r.outstanding_after)}</td></tr>)}</tbody></table></div><div className="mt-3 flex flex-wrap justify-between gap-2"><strong>฿{money(approved.total_amount)}</strong><Button className={primary} disabled={busy} onClick={() => { if (window.confirm("Confirm actual receipt of ฿" + money(approved.total_amount) + "?")) commit({ kind: "payment", id: record.id, data: { ...payload, request_id: newRequestId(), preview_token: approved.preview_token } }); }}>Confirm payment</Button></div></section>}
    <ErrorMessage message={error}/>
  </div>;
}
