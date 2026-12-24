import { useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useDebounce } from "@/hooks/useDebounce";
import { getReceivables, previewPayment } from "@/services/payment.service";
import type { PaymentCreate, PaymentMethod, PaymentPreview, PaymentRequest, Receivable } from "@/types/payment";
import { getApiErrorMessage } from "@/utils/apiError";
import { dateLabel, money, newRequestId, todayBangkok } from "@/features/returns/returnUtils";
import { fromCents, toCents, withinMoneyLimit } from "./paymentMoney";

const SIZE = 25;
const panel = "rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5";
const field = "min-h-9 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900";
const primary = "bg-[#163653] text-white hover:bg-[#20496D]";
type Selection = { row: Receivable; amount: string };

export default function PaymentCreateForm({ customerId, seed, onBack, onConfirm }: {
  customerId: string; seed: Receivable; onBack: () => void; onConfirm: (data: PaymentCreate) => void;
}) {
  const [selected, setSelected] = useState<Record<string, Selection>>(() => ({
    [seed.invoice_id]: { row: seed, amount: seed.outstanding_amount },
  }));
  const [search, setSearch] = useState("");
  const term = useDebounce(search, 300);
  const [page, setPage] = useState(0);
  const [paymentDate, setPaymentDate] = useState(todayBangkok);
  const [method, setMethod] = useState<PaymentMethod>("bank_transfer");
  const [reference, setReference] = useState("");
  const [notes, setNotes] = useState("");
  const [preview, setPreview] = useState<{ key: string; result: PaymentPreview } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const lock = useRef(false);
  const list = useQuery({
    queryKey: ["receivables", "payment-picker", customerId, term, page],
    queryFn: () => getReceivables({ customer_id: customerId, search: term || undefined, skip: page * SIZE, limit: SIZE + 1 }),
    enabled: term === search,
  });
  const rows = list.data?.slice(0, SIZE) ?? [];
  const selections = Object.values(selected);
  const total = selections.reduce((sum, s) => sum + (toCents(s.amount) ?? 0n), 0n);
  const valid = selections.length > 0 && selections.length <= 1000 && withinMoneyLimit(total)
    && selections.every(s => {
      const amount = toCents(s.amount);
      const max = toCents(s.row.outstanding_amount);
      return amount !== null && amount > 0n && max !== null && amount <= max && paymentDate >= s.row.invoice_date;
    }) && paymentDate <= todayBangkok();
  const payload: PaymentRequest = {
    customer_id: customerId, payment_date: paymentDate, payment_method: method,
    reference: reference.trim() || null, notes: notes.trim() || null,
    total_amount: fromCents(total),
    allocations: selections.map(s => ({ invoice_id: s.row.invoice_id, amount: fromCents(toCents(s.amount) ?? 0n) })),
  };
  const key = JSON.stringify(payload);
  const currentPreview = valid && preview && preview.key === key ? preview.result : null;

  function choose(row: Receivable, checked: boolean) {
    setSelected(old => {
      const next = { ...old };
      if (checked) next[row.invoice_id] = { row, amount: row.outstanding_amount };
      else delete next[row.invoice_id];
      return next;
    });
    setPreview(null);
  }
  async function calculate() {
    if (!valid || lock.current) return;
    lock.current = true; setBusy(true); setPreview(null); setError("");
    try { setPreview({ key, result: await previewPayment(payload) }); }
    catch (err) { setError(getApiErrorMessage(err)); }
    finally { lock.current = false; setBusy(false); }
  }
  function confirm() {
    if (!currentPreview || lock.current || busy) return;
    if (window.confirm(`Confirm receipt of ฿${money(currentPreview.total_amount)} from this customer?`)) {
      onConfirm({ ...payload, request_id: newRequestId(), preview_token: currentPreview.preview_token });
    }
  }
  return <div className="space-y-4 text-slate-900">
    <header className="flex items-center justify-between gap-3"><h1 className="text-xl font-semibold text-[#163653]">Record payment / รับชำระเงิน</h1><Button variant="outline" disabled={busy} onClick={onBack}>Back</Button></header>
    <section className={panel}>
      <h2 className="font-semibold text-[#163653]">{seed.customer_name}</h2><p className="text-xs text-slate-500">{seed.customer_code}</p>
      <div className="mt-4 grid gap-3 sm:grid-cols-2">
        <label className="space-y-1 text-sm">Payment date<Input type="date" value={paymentDate} max={todayBangkok()} disabled={busy} onChange={e => setPaymentDate(e.target.value)}/></label>
        <label className="space-y-1 text-sm">Payment method<select className={field} value={method} disabled={busy} onChange={e => setMethod(e.target.value as PaymentMethod)}><option value="bank_transfer">Bank transfer / เงินโอน</option><option value="cash">Cash / เงินสด</option><option value="cheque">Cleared cheque / เช็ค</option><option value="other">Other / อื่น ๆ</option></select></label>
        <label className="space-y-1 text-sm">Reference<Input value={reference} maxLength={255} disabled={busy} onChange={e => setReference(e.target.value)} placeholder="Transfer or cheque reference"/></label>
        <label className="space-y-1 text-sm">Notes<Input value={notes} maxLength={5000} disabled={busy} onChange={e => setNotes(e.target.value)}/></label>
      </div>
    </section>
    <section className={panel}>
      <div className="flex flex-wrap items-center justify-between gap-2"><h2 className="font-semibold text-[#163653]">Select additional outstanding invoices</h2><Input className="max-w-xs" value={search} maxLength={255} placeholder="Search invoice number" disabled={busy} onChange={e => {setSearch(e.target.value);setPage(0);}}/></div>
      {term !== search || list.isPending ? <p className="py-4 text-sm text-slate-500">Loading invoices...</p> : list.isError ? <p role="alert" className="text-red-700">{getApiErrorMessage(list.error)}</p> : <>
        <div className="mt-3 overflow-x-auto"><table className="w-full min-w-[580px] text-left text-sm"><thead className="bg-slate-50 text-xs text-slate-600"><tr><th className="p-2">Select</th><th className="p-2">Invoice</th><th className="p-2">Due date</th><th className="p-2 text-right">Outstanding (฿)</th></tr></thead><tbody>{rows.map(r => <tr key={r.invoice_id} className="border-b"><td className="p-2"><input type="checkbox" aria-label={`Select ${r.invoice_number}`} className="h-4 w-4 accent-[#163653]" checked={r.invoice_id in selected} disabled={busy} onChange={e => choose(r,e.target.checked)}/></td><td className="p-2">{r.invoice_number}</td><td className="p-2">{dateLabel(r.due_date)}</td><td className="p-2 text-right">{money(r.outstanding_amount)}</td></tr>)}
        {rows.length===0 && <tr><td colSpan={4} className="p-4 text-center text-slate-500">No matching outstanding invoices.</td></tr>}</tbody></table></div>
        <div className="mt-3 flex justify-between"><span className="text-sm">Page {page+1}</span><div className="flex gap-2"><Button size="sm" variant="outline" disabled={page===0 || busy || list.isFetching} onClick={() => setPage(p=>p-1)}>Previous</Button><Button size="sm" variant="outline" disabled={(list.data?.length??0)<=SIZE || busy || list.isFetching} onClick={() => setPage(p=>p+1)}>Next</Button></div></div>
      </>}
    </section>
    <section className={panel}>
      <h2 className="mb-3 font-semibold text-[#163653]">Payment allocations ({selections.length})</h2>
      <div className="overflow-x-auto"><table className="w-full min-w-[560px] text-sm"><thead className="bg-slate-50"><tr><th className="p-2 text-left">Invoice</th><th className="p-2 text-right">Outstanding</th><th className="p-2 text-left">Payment amount (฿)</th><th className="p-2"></th></tr></thead><tbody>{selections.map(s => <tr key={s.row.invoice_id} className="border-b"><td className="p-2">{s.row.invoice_number}</td><td className="p-2 text-right">{money(s.row.outstanding_amount)}</td><td className="p-2"><Input className="w-36" type="text" inputMode="decimal" aria-label={`Amount for ${s.row.invoice_number}`} value={s.amount} disabled={busy} onChange={e=>setSelected(old=>({...old,[s.row.invoice_id]:{...s,amount:e.target.value}}))}/></td><td className="p-2"><Button size="sm" variant="outline" disabled={busy} onClick={()=>choose(s.row,false)}>Remove</Button></td></tr>)}</tbody></table></div>
      <div className="mt-4 flex items-center justify-between rounded-lg bg-slate-100 p-3"><span>Total payment</span><strong className="text-lg text-[#163653]">฿{money(fromCents(total))}</strong></div>
      {!valid && <p className="mt-2 text-sm text-red-700">Select at least one invoice, enter positive amounts within each outstanding balance and choose a valid payment date.</p>}
      <div className="mt-4 flex justify-end"><Button variant="outline" disabled={!valid || busy} onClick={()=>void calculate()}>{busy?"Calculating...":"Preview payment"}</Button></div>
    </section>
    {currentPreview && <section className={panel}><h2 className="font-semibold text-[#163653]">Server-confirmed preview</h2><div className="mt-3 overflow-x-auto"><table className="w-full min-w-[560px] text-sm"><thead className="bg-slate-50"><tr><th className="p-2 text-left">Invoice</th><th className="p-2 text-right">Before</th><th className="p-2 text-right">Payment</th><th className="p-2 text-right">After</th></tr></thead><tbody>{currentPreview.allocations.map(r=><tr className="border-b" key={r.invoice_id}><td className="p-2">{r.invoice_number}</td><td className="p-2 text-right">{money(r.outstanding_before)}</td><td className="p-2 text-right">{money(r.amount)}</td><td className="p-2 text-right">{money(r.outstanding_after)}</td></tr>)}</tbody></table></div><div className="mt-4 flex flex-wrap justify-between gap-2"><strong>Total ฿{money(currentPreview.total_amount)}</strong><Button className={primary} disabled={busy} onClick={confirm}>Confirm payment</Button></div></section>}
    {error && <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">{error}</p>}
  </div>;
}
