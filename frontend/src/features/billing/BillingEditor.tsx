import { useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useDebounce } from "@/hooks/useDebounce";
import { getBillingCustomers, getEligibleInvoices, previewBilling } from "@/services/billing.service";
import { getApiErrorMessage } from "@/utils/apiError";
import { money, newRequestId, todayBangkok } from "@/features/returns/returnUtils";
import { fromCents, toCents, withinMoneyLimit } from "@/features/payments/paymentMoney";
import type { BillingCustomer, BillingFull, BillingInvoice, BillingOperation, BillingPeriod, BillingPreview, BillingRequest } from "@/types/billing";
import { ErrorMessage, InvoiceTable, Pagination } from "./BillingShared";
import { panel, primary, field, SIZE } from "./billingUi";

const MAX = 1000;
function monthStart() { return todayBangkok().slice(0, 7) + "-01"; }

export default function BillingEditor({ draft, back, commit }: {
  draft?: BillingFull; back: () => void; commit: (operation: BillingOperation) => void;
}) {
  const [customer, setCustomer] = useState<BillingCustomer | null>(() => draft ? {
    id: draft.customer_id, name: draft.customer_snapshot.name || "", code: draft.customer_snapshot.code || "",
  } : null);
  const [customerSearch, setCustomerSearch] = useState("");
  const customerTerm = useDebounce(customerSearch, 300);
  const [customerPage, setCustomerPage] = useState(0);
  const [periodStart, setPeriodStart] = useState(draft?.period_start ?? monthStart());
  const [periodEnd, setPeriodEnd] = useState(draft?.period_end ?? todayBangkok());
  const [billingDate, setBillingDate] = useState(draft?.billing_date ?? todayBangkok());
  const [dueDate, setDueDate] = useState(draft?.due_date ?? todayBangkok());
  const [notes, setNotes] = useState(draft?.notes ?? "");
  const [instructions, setInstructions] = useState(draft?.payment_instructions ?? "");
  const [selected, setSelected] = useState<Record<string, BillingInvoice>>(() => Object.fromEntries(
    (draft?.items ?? []).map(item => [item.invoice_id, item.current_balance ?? item])
  ));
  const [search, setSearch] = useState("");
  const term = useDebounce(search, 300);
  const [page, setPage] = useState(0);
  const [preview, setPreview] = useState<{ key: string; value: BillingPreview } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const lock = useRef(false);
  const period: BillingPeriod = { customer_id: customer?.id ?? "", period_start: periodStart, period_end: periodEnd, billing_date: billingDate };
  const datesValid = Boolean(periodStart && periodEnd && billingDate && periodStart <= periodEnd && periodStart <= billingDate);
  const datesOkay = datesValid && Boolean(dueDate && dueDate >= billingDate);
  const customerQuery = useQuery({
    queryKey: ["billing-customers", customerTerm, customerPage],
    queryFn: () => getBillingCustomers(customerTerm, customerPage * SIZE, SIZE + 1),
    enabled: !customer && customerTerm === customerSearch,
  });
  const invoices = useQuery({
    queryKey: ["billing-eligible", period, term, page],
    queryFn: () => getEligibleInvoices(period, term, page * SIZE, SIZE + 1),
    enabled: Boolean(customer && datesValid && term === search),
    staleTime: 0,
  });
  const chosen = Object.values(selected);
  const total = chosen.reduce((sum, row) => sum + (toCents(row.outstanding_amount) ?? 0n), 0n);
  const valid = Boolean(customer && datesOkay && chosen.length > 0 && chosen.length <= MAX && withinMoneyLimit(total)
    && chosen.every(row => (toCents(row.outstanding_amount) ?? 0n) > 0n
      && row.invoice_date >= periodStart && row.invoice_date <= periodEnd && row.invoice_date <= billingDate));
  const payload: BillingRequest = { ...period, due_date: dueDate, notes: notes.trim() || null, payment_instructions: instructions.trim() || null, invoice_ids: Object.keys(selected).sort() };
  const key = JSON.stringify(payload);
  const approved = valid && preview?.key === key ? preview.value : null;

  function chooseCustomer(value: BillingCustomer) {
    setCustomer(value); setSelected({}); setPage(0); setPreview(null); setError("");
  }
  function toggle(row: BillingInvoice, checked: boolean) {
    if (checked && !selected[row.invoice_id] && chosen.length >= MAX) {
      setError("A statement supports up to 1,000 invoices."); return;
    }
    setSelected(old => {
      const next = { ...old };
      if (checked) next[row.invoice_id] = row; else delete next[row.invoice_id];
      return next;
    });
    setPreview(null);
  }
  function changeDate(which: "start" | "end" | "billing", value: string) {
    const start = which === "start" ? value : periodStart;
    const end = which === "end" ? value : periodEnd;
    const bill = which === "billing" ? value : billingDate;
    if (which === "start") setPeriodStart(value);
    if (which === "end") setPeriodEnd(value);
    if (which === "billing") setBillingDate(value);
    if (start && end && bill && start <= end && start <= bill) {
      setSelected(old => Object.fromEntries(Object.entries(old).filter(([, row]) => row.invoice_date >= start && row.invoice_date <= end && row.invoice_date <= bill)));
    }
    setPage(0); setPreview(null);
  }
  async function selectAll() {
    if (lock.current || !customer || !datesValid || term !== search) return;
    lock.current = true; setBusy(true); setError(""); setPreview(null);
    try {
      const next = { ...selected };
      let offset = 0;
      for (;;) {
        const rows = await getEligibleInvoices(period, term, offset, 250);
        for (const row of rows) next[row.invoice_id] = row;
        if (Object.keys(next).length > MAX) throw new Error("More than 1,000 invoices selected. Narrow the date range or search.");
        if (rows.length < 250) break;
        offset += rows.length;
        if (offset > MAX) throw new Error("Too many eligible invoices. Narrow your search.");
      }
      setSelected(next);
    } catch (err) { setError(getApiErrorMessage(err)); }
    finally { lock.current = false; setBusy(false); }
  }
  async function calculate() {
    if (!valid || lock.current) return;
    lock.current = true; setBusy(true); setError(""); setPreview(null);
    try { setPreview({ key, value: await previewBilling(payload) }); }
    catch (err) { setError(getApiErrorMessage(err)); }
    finally { lock.current = false; setBusy(false); }
  }
  const rows = invoices.data?.slice(0, SIZE) ?? [];
  return <div className="space-y-4">
    <header className="flex flex-wrap items-center justify-between gap-3"><div><h1 className="text-xl font-semibold text-[#163653]">{draft ? "Edit billing draft" : "Create billing statement"}</h1><p className="text-sm text-slate-600">ใบวางบิล</p></div><Button variant="outline" disabled={busy} onClick={back}>Back</Button></header>
    <section className={panel}><h2 className="font-semibold text-[#163653]">Customer</h2>
      {customer ? <div className="mt-3 flex flex-wrap items-center justify-between gap-3 rounded-lg bg-slate-50 p-3"><div><strong>{customer.name}</strong><p className="text-sm text-slate-600">{customer.code}</p></div><Button variant="outline" disabled={busy} onClick={() => { if (chosen.length && !window.confirm("Change customer and clear selected invoices?")) return; setCustomer(null); setSelected({}); setPreview(null); setPage(0); }}>Change customer</Button></div> : <>
      <Input className="mt-3" placeholder="Search customer code or name" value={customerSearch} maxLength={255} onChange={e => { setCustomerSearch(e.target.value); setCustomerPage(0); }}/>{customerTerm !== customerSearch || customerQuery.isPending ? <p className="py-4 text-sm">Loading customers...</p> : customerQuery.isError ? <ErrorMessage message={getApiErrorMessage(customerQuery.error)}/> : <div className="mt-2 space-y-1">{(customerQuery.data ?? []).slice(0, SIZE).map(c => <button type="button" key={c.id} className="flex w-full items-center justify-between rounded-md border border-slate-200 p-2 text-left text-sm hover:bg-slate-50" onClick={() => chooseCustomer(c)}><span>{c.name}</span><span className="text-slate-500">{c.code}</span></button>)}{!customerQuery.data?.length && <p className="py-3 text-sm text-slate-500">No customers found.</p>}<Pagination page={customerPage} more={(customerQuery.data?.length ?? 0) > SIZE} onChange={setCustomerPage} disabled={customerQuery.isFetching}/></div>}</>}
    </section>
    <section className={panel}><h2 className="font-semibold text-[#163653]">Billing period and dates</h2><div className="mt-3 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      <label className="space-y-1 text-sm">Period start<Input type="date" value={periodStart} disabled={busy} onChange={e => changeDate("start", e.target.value)}/></label>
      <label className="space-y-1 text-sm">Period end<Input type="date" value={periodEnd} disabled={busy} onChange={e => changeDate("end", e.target.value)}/></label>
      <label className="space-y-1 text-sm">Billing date<Input type="date" value={billingDate} disabled={busy} onChange={e => changeDate("billing", e.target.value)}/></label>
      <label className="space-y-1 text-sm">Payment due date<Input type="date" min={billingDate} value={dueDate} disabled={busy} onChange={e => setDueDate(e.target.value)}/></label>
    </div>{!datesOkay && <p className="mt-2 text-sm text-red-700">Enter valid dates and a due date on or after the billing date.</p>}<div className="mt-3 grid gap-3 sm:grid-cols-2"><label className="space-y-1 text-sm">Notes<textarea className={field} value={notes} maxLength={5000} rows={3} disabled={busy} onChange={e => setNotes(e.target.value)}/></label><label className="space-y-1 text-sm">Payment instructions<textarea className={field} value={instructions} maxLength={5000} rows={3} disabled={busy} onChange={e => setInstructions(e.target.value)}/></label></div></section>
    {customer && datesValid && <section className={panel}><div className="mb-3 flex flex-wrap items-center justify-between gap-2"><h2 className="font-semibold text-[#163653]">Eligible invoices</h2><Input className="max-w-xs" placeholder="Search invoice" value={search} maxLength={255} disabled={busy} onChange={e => { setSearch(e.target.value); setPage(0); }}/></div>
      <div className="mb-3 flex flex-wrap gap-2"><Button size="sm" variant="outline" disabled={busy || term !== search || invoices.isError} onClick={() => void selectAll()}>Select all matching</Button><Button size="sm" variant="outline" disabled={busy} onClick={() => { setSelected({}); setPreview(null); }}>Deselect all</Button><Button size="sm" variant="outline" disabled={busy || invoices.isFetching} onClick={() => void invoices.refetch()}>Refresh</Button></div>
      {term !== search || invoices.isPending ? <p className="py-4 text-sm">Loading eligible invoices...</p> : invoices.isError ? <ErrorMessage message={getApiErrorMessage(invoices.error)}/> : <><InvoiceTable rows={rows} selected={selected} onToggle={toggle} busy={busy}/><Pagination page={page} more={(invoices.data?.length ?? 0) > SIZE} onChange={setPage} disabled={busy || invoices.isFetching}/></>}
    </section>}
    <section className={panel}><h2 className="mb-3 font-semibold text-[#163653]">Selected invoices ({chosen.length})</h2><InvoiceTable rows={chosen} selected={selected} onToggle={toggle} busy={busy}/><div className="mt-3 flex flex-wrap justify-between gap-2 rounded-lg bg-slate-50 p-3"><span>Estimated total</span><strong className="text-lg text-[#163653]">฿{money(fromCents(total))}</strong></div><p className="mt-2 text-xs text-slate-500">Uncheck a selected invoice to remove it. Preview recalculates live balances.</p><div className="mt-3 flex justify-end"><Button variant="outline" disabled={!valid || busy} onClick={() => void calculate()}>{busy ? "Working..." : "Preview statement"}</Button></div></section>
    {approved && <section className={panel}><h2 className="mb-3 font-semibold text-[#163653]">Server preview · {approved.customer_snapshot.name}</h2><InvoiceTable rows={approved.items}/><div className="mt-3 flex flex-wrap items-center justify-between gap-2"><strong>Total ฿{money(approved.total_amount)}</strong><Button className={primary} disabled={busy} onClick={() => commit(draft ? { kind:"update", id:draft.id, data:{ ...payload, expected_revision:draft.revision, preview_token:approved.preview_token } } : { kind:"create", data:{ ...payload, request_id:newRequestId(), preview_token:approved.preview_token } })}>{draft ? "Save changes" : "Save draft"}</Button></div></section>}
    <ErrorMessage message={error}/>
  </div>;
}
