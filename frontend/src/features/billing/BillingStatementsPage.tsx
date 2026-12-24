import { useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useDebounce } from "@/hooks/useDebounce";
import { getApiErrorMessage } from "@/utils/apiError";
import { dateLabel, definitelyRejected, money } from "@/features/returns/returnUtils";
import { getBillingStatements, getBillingStatement, getBillingPayments, previewSavedBilling, createBilling, updateBilling, issueBilling, cancelBilling, createBillingPayment } from "@/services/billing.service";
import type { BillingFull, BillingOperation, BillingPreview, CollectionStatus } from "@/types/billing";
import type { Receivable } from "@/types/payment";
import BillingEditor from "./BillingEditor";
import BillingCentre from "./BillingCentre";
import BillingPdfActions from "./BillingPdfActions";
import BillingStatementPaymentForm from "./BillingStatementPaymentForm";
import { BillingBadge, ErrorMessage, InvoiceTable, Pagination } from "./BillingShared";
import { panel, field, primary, SIZE } from "./billingUi";

const STORAGE = "ptbiz-billing-pending";
function loadPending(): BillingOperation | null {
  try {
    const value = JSON.parse(sessionStorage.getItem(STORAGE) ?? "null");
    if (value && ["create", "update", "issue", "cancel", "payment"].includes(value.kind)
      && value.data && (value.kind === "create" || typeof value.id === "string")) return value as BillingOperation;
  } catch { /* Storage may be unavailable. */ }
  return null;
}
function savePending(value: BillingOperation | null) {
  try {
    if (value) sessionStorage.setItem(STORAGE, JSON.stringify(value));
    else sessionStorage.removeItem(STORAGE);
  } catch { /* In-memory pending state still prevents repeated submissions. */ }
}
const fresh = { staleTime: 0, refetchOnMount: "always" as const, refetchOnWindowFocus: true };
function amountLabel(amount: string | null) { return amount === null ? "—" : "฿" + money(amount); }

function BillingList({ create, view }: { create: () => void; view: (id: string) => void }) {
  const [search, setSearch] = useState("");
  const term = useDebounce(search, 300);
  const [status, setStatus] = useState<CollectionStatus | "">("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [overdue, setOverdue] = useState(false);
  const [page, setPage] = useState(0);
  const datesValid = !from || !to || from <= to;
  const filters = { search: term.trim() || undefined, status: status || undefined, date_from: from || undefined, date_to: to || undefined, overdue_only: overdue, skip: page * SIZE, limit: SIZE + 1 };
  const query = useQuery({ queryKey: ["billing-statements", "list", filters], queryFn: () => getBillingStatements(filters), enabled: datesValid && search === term, ...fresh });
  const rows = query.data?.slice(0, SIZE) ?? [];
  return <div className="space-y-4">
    <header className="flex flex-wrap items-center justify-between gap-3"><div><h1 className="text-2xl font-semibold text-[#163653]">Billing Statements</h1><p className="text-sm text-slate-600">ใบวางบิล</p></div><Button className={primary} onClick={create}>+ New Billing Statement</Button></header>
    <section className={panel}><div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      <label className="space-y-1 text-sm">Search<Input value={search} maxLength={255} placeholder="Statement or customer" onChange={e => {setSearch(e.target.value); setPage(0);}}/></label>
      <label className="space-y-1 text-sm">Status<select className={field} value={status} onChange={e => {setStatus(e.target.value as CollectionStatus | ""); setPage(0);}}><option value="">All statuses</option><option value="draft">Draft</option><option value="issued">Issued</option><option value="partially_paid">Partially paid</option><option value="paid">Paid / settled</option><option value="cancelled">Cancelled</option></select></label>
      <label className="space-y-1 text-sm">Billing date from<Input type="date" value={from} onChange={e => {setFrom(e.target.value); setPage(0);}}/></label>
      <label className="space-y-1 text-sm">Billing date to<Input type="date" value={to} onChange={e => {setTo(e.target.value); setPage(0);}}/></label>
    </div><div className="mt-3 flex items-center justify-between gap-2"><label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={overdue} onChange={e => {setOverdue(e.target.checked); setPage(0);}}/>Overdue only</label><Button variant="outline" size="sm" disabled={!datesValid || query.isFetching || term !== search} onClick={() => void query.refetch()}>Refresh</Button></div></section>
    <section className={panel}>{!datesValid ? <ErrorMessage message="Start date cannot be after end date."/> : term !== search || query.isPending ? <p className="py-5 text-sm">Loading statements...</p> : query.isError ? <ErrorMessage message={getApiErrorMessage(query.error)}/> : <>
      <div className="overflow-x-auto"><table className="w-full min-w-[850px] text-left text-sm"><thead className="bg-slate-50 text-xs text-slate-600"><tr>{["Statement", "Customer", "Billing date", "Due date", "Document total", "Current balance", "Status", ""].map((title, i) => <th key={i} className={i === 4 || i === 5 ? "p-2 text-right" : "p-2"}>{title}</th>)}</tr></thead><tbody>
      {rows.map(r => <tr key={r.id} className="border-b"><td className="p-2 font-medium text-[#163653]">{r.billing_statement_number ?? "Draft"}</td><td className="p-2">{r.customer_snapshot.name}<div className="text-xs text-slate-500">{r.customer_snapshot.code}</div></td><td className="p-2">{dateLabel(r.billing_date)}</td><td className="p-2">{dateLabel(r.due_date)}</td><td className="p-2 text-right">{amountLabel(r.total_amount)}</td><td className="p-2 text-right">{amountLabel(r.current_outstanding_amount)}</td><td className="p-2"><BillingBadge record={r}/></td><td className="p-2"><Button variant="outline" size="sm" onClick={() => view(r.id)}>View</Button></td></tr>)}
      {!rows.length && <tr><td colSpan={8} className="p-6 text-center text-slate-500">No billing statements found.</td></tr>}</tbody></table></div>
      <Pagination page={page} more={(query.data?.length ?? 0) > SIZE} disabled={query.isFetching} onChange={setPage}/>
    </>}</section>
  </div>;
}

function PaymentHistory({ id }: { id: string }) {
  const navigate = useNavigate();
  const [page, setPage] = useState(0);
  const query = useQuery({ queryKey: ["billing-statements", "payments", id, page], queryFn: () => getBillingPayments(id, page * SIZE, SIZE + 1), ...fresh });
  const rows = query.data?.slice(0, SIZE) ?? [];
  return <section className={panel}><h2 className="mb-3 font-semibold text-[#163653]">Associated payment receipts</h2>
    {query.isPending ? <p className="text-sm">Loading receipts...</p> : query.isError ? <ErrorMessage message={getApiErrorMessage(query.error)}/> : <>
    <div className="overflow-x-auto"><table className="w-full min-w-[720px] text-left text-sm"><thead className="bg-slate-50"><tr><th className="p-2">Receipt</th><th className="p-2">Date</th><th className="p-2">Method / status</th><th className="p-2 text-right">Whole receipt</th><th className="p-2 text-right">Allocated to statement invoices</th><th className="p-2">Allocations</th></tr></thead><tbody>{rows.map(r => <tr key={r.payment_id} className="border-b"><td className="p-2"><button className="font-medium text-blue-800 underline" onClick={() => navigate("/payments?paymentId=" + encodeURIComponent(r.payment_id))}>{r.payment_number}</button>{r.recorded_before_statement_issue && <p className="text-xs text-slate-500">Before issue</p>}</td><td className="p-2">{dateLabel(r.payment_date)}</td><td className="p-2">{r.payment_method.replaceAll("_", " ")}<p className={r.status === "cancelled" ? "text-red-700" : "text-slate-600"}>{r.status}</p></td><td className="p-2 text-right">{amountLabel(r.total_payment_amount)}</td><td className="p-2 text-right">{amountLabel(r.statement_allocated_amount)}</td><td className="p-2">{r.allocations.map(a => <div key={a.invoice_id}>{a.invoice_number}: {amountLabel(a.amount)}</div>)}</td></tr>)}{!rows.length && <tr><td colSpan={6} className="p-4 text-center text-slate-500">No associated payments.</td></tr>}</tbody></table></div><Pagination page={page} more={(query.data?.length ?? 0) > SIZE} disabled={query.isFetching} onChange={setPage}/></>}
  </section>;
}

function BillingDetail({ record, back, edit, payment, commit, refresh }: { record: BillingFull; back: () => void; edit: () => void; payment: () => void; commit: (op: BillingOperation) => void; refresh: () => void }) {
  const [preview, setPreview] = useState<{ revision: number; value: BillingPreview } | null>(null);
  const [reason, setReason] = useState("");
  const [showCancel, setShowCancel] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const lock = useRef(false);
  const approved = preview?.revision === record.revision ? preview.value : null;
  const current = record.items.map(i => i.current_balance).filter((r): r is Receivable => r !== null);
  async function calculate() {
    if (lock.current) return;
    lock.current = true; setBusy(true); setError(""); setPreview(null);
    try { setPreview({ revision: record.revision, value: await previewSavedBilling(record.id) }); }
    catch (err) { setError(getApiErrorMessage(err)); }
    finally { lock.current = false; setBusy(false); }
  }
  return <div className="space-y-4">
    <header className="flex flex-wrap justify-between gap-2"><div><h1 className="text-xl font-semibold text-[#163653]">{record.billing_statement_number ?? "Billing statement draft"}</h1><BillingBadge record={record}/></div><div className="flex flex-wrap gap-2"><Button variant="outline" disabled={busy} onClick={back}>Back</Button><Button variant="outline" disabled={busy} onClick={() => {setPreview(null); refresh();}}>Refresh</Button>{record.status === "draft" && <Button variant="outline" disabled={busy} onClick={edit}>Edit draft</Button>}{record.status === "issued" && current.some(r => r.invoice_status === "issued" && Number(r.outstanding_amount) > 0) && <Button className={primary} disabled={busy} onClick={payment}>Record payment</Button>}</div></header>
    <section className={panel}><div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4"><div><p className="text-xs text-slate-500">Customer</p><strong>{record.customer_snapshot.name}</strong><p className="text-sm">{record.customer_snapshot.code}</p><p className="text-sm whitespace-pre-wrap">{record.customer_snapshot.billing_address}</p></div><div><p className="text-xs text-slate-500">Billing period</p><p>{dateLabel(record.period_start)} – {dateLabel(record.period_end)}</p></div><div><p className="text-xs text-slate-500">Billing date</p><p>{dateLabel(record.billing_date)}</p></div><div><p className="text-xs text-slate-500">Payment due date</p><p>{dateLabel(record.due_date)}</p></div></div>
      <div className="mt-4 grid gap-3 sm:grid-cols-2"><div className="rounded-lg bg-slate-50 p-3"><p className="text-sm text-slate-600">Document total</p><strong className="text-xl text-[#163653]">{amountLabel(record.total_amount)}</strong></div><div className="rounded-lg bg-slate-50 p-3"><p className="text-sm text-slate-600">Current outstanding</p><strong className="text-xl text-[#163653]">{amountLabel(record.current_outstanding_amount)}</strong></div></div>
      {record.notes && <p className="mt-3 whitespace-pre-wrap text-sm">Notes: {record.notes}</p>}{record.payment_instructions && <p className="mt-2 whitespace-pre-wrap text-sm">Payment instructions: {record.payment_instructions}</p>}
      {record.status === "cancelled" && <p className="mt-3 rounded bg-red-50 p-3 text-sm text-red-800">Cancelled: {record.cancellation_reason}</p>}
    </section>
    <BillingPdfActions statementId={record.id} statementNumber={record.billing_statement_number ?? "billing-draft-" + record.id}/>
    <section className={panel}><h2 className="mb-3 font-semibold text-[#163653]">{record.status === "draft" ? "Saved draft amounts" : "Original statement amounts"}</h2><InvoiceTable rows={record.items}/></section>
    {current.length > 0 && <section className={panel}><h2 className="mb-3 font-semibold text-[#163653]">Current invoice balances</h2><InvoiceTable rows={current}/></section>}
    {record.status === "draft" && <section className={panel}><div className="flex flex-wrap justify-between gap-2"><div><h2 className="font-semibold text-[#163653]">Issue billing statement</h2><p className="text-sm text-slate-600">Review fresh balances before issue.</p></div><Button variant="outline" disabled={busy} onClick={() => void calculate()}>{busy ? "Working..." : "Preview before issue"}</Button></div>
      {approved && <div className="mt-3"><InvoiceTable rows={approved.items}/><div className="mt-3 flex flex-wrap justify-between gap-2"><strong>{amountLabel(approved.total_amount)}</strong><Button className={primary} disabled={busy} onClick={() => { if (window.confirm("Issue this billing statement for " + amountLabel(approved.total_amount) + "?")) commit({kind:"issue", id:record.id,data:{expected_revision:record.revision,preview_token:approved.preview_token}}); }}>Issue statement</Button></div></div>}
    </section>}
    {record.status !== "draft" && <PaymentHistory id={record.id}/>}
    {record.status === "issued" && <section className={panel}><Button variant="outline" disabled={busy} onClick={() => setShowCancel(!showCancel)}>{showCancel ? "Close cancellation" : "Cancel statement"}</Button>{showCancel && <div className="mt-3 space-y-3"><p className="text-sm text-slate-600">Cancellation releases the invoices for another statement. It does not reverse payments or cancel invoices. The historical document is retained.</p><label className="block text-sm">Reason<textarea className={field} value={reason} rows={3} maxLength={1000} onChange={e => setReason(e.target.value)}/></label><Button variant="destructive" disabled={!reason.trim() || busy} onClick={() => { if (window.confirm("Cancel this billing statement? Existing payments will remain.")) commit({kind:"cancel",id:record.id,data:{expected_revision:record.revision,reason:reason.trim()}}); }}>Confirm cancellation</Button></div>}</section>}
    <ErrorMessage message={error}/>
  </div>;
}

function DetailLoader({ id, mode, back, view, changeMode, commit }: { id: string; mode: string | null; back: () => void; view: () => void; changeMode: (mode: string) => void; commit: (op: BillingOperation) => void }) {
  const query = useQuery({ queryKey: ["billing-statements", "detail", id], queryFn: () => getBillingStatement(id), ...fresh });
  if (query.isPending) return <p className="p-4">Loading billing statement...</p>;
  if (query.isError) return <div className="space-y-3"><ErrorMessage message={getApiErrorMessage(query.error)}/><Button variant="outline" onClick={back}>Back</Button><Button variant="outline" onClick={() => void query.refetch()}>Retry</Button></div>;
  const record = query.data;
  if (mode === "edit" && record.status === "draft") return <BillingEditor draft={record} back={view} commit={commit}/>;
  if (mode === "payment" && record.status === "issued") return <BillingStatementPaymentForm record={record} back={view} commit={commit}/>;
  return <BillingDetail record={record} back={back} edit={() => changeMode("edit")} payment={() => changeMode("payment")} commit={commit} refresh={() => void query.refetch()}/>;
}

export default function BillingStatementsPage() {
  const qc = useQueryClient();
  const [params, setParams] = useSearchParams();
  const [pending, setPending] = useState<BillingOperation | null>(loadPending);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const lock = useRef(false);
  async function refresh() {
    await Promise.all(["billing-statements", "billing-eligible", "payments", "receivables", "sales-returns", "invoices"].map(key => qc.invalidateQueries({ queryKey: [key] })));
  }
  async function submit(operation: BillingOperation) {
    if (lock.current) return;
    lock.current = true; setBusy(true); setError(""); setNotice(""); setPending(operation); savePending(operation);
    try {
      let id: string;
      switch (operation.kind) {
        case "create": id = (await createBilling(operation.data)).id; break;
        case "update": id = (await updateBilling(operation.id, operation.data)).id; break;
        case "issue": id = (await issueBilling(operation.id, operation.data)).id; break;
        case "cancel": id = (await cancelBilling(operation.id, operation.data)).id; break;
        case "payment": {
          const receipt = await createBillingPayment(operation.id, operation.data);
          id = operation.id; setNotice("Payment recorded: " + receipt.payment_number); break;
        }
      }
      savePending(null); setPending(null); setParams({id}); await refresh();
    } catch (err) {
      const known = definitelyRejected(err);
      if (known) {
        savePending(null); setPending(null);
        if (operation.kind !== "create") setParams({id:operation.id});
        await refresh();
      }
      setError(getApiErrorMessage(err) + (known ? " Review the latest statement and receipt history before submitting again." : " The outcome is uncertain. Retry the saved request, not a new one."));
    } finally { lock.current = false; setBusy(false); }
  }
  const id = params.get("id");
  const mode = params.get("mode");
  const back = () => { setError(""); setNotice(""); setParams({}); };
  if (pending) return <div className="space-y-4"><h1 className="text-xl font-semibold text-[#163653]">Billing Statements</h1><section className={panel}><p className="font-medium">{busy ? "Submitting request..." : "A billing request is awaiting confirmation."}</p><p className="mt-2 text-sm text-slate-600">Retry the same request to avoid duplicate documents or payments. Do not create a new payment for the same receipt.</p><div className="mt-3"><ErrorMessage message={error}/></div><Button className={primary + " mt-3"} disabled={busy} onClick={() => void submit(pending)}>{busy ? "Submitting..." : "Retry saved request"}</Button></section></div>;
  return <div className="space-y-4 text-slate-900"><ErrorMessage message={error}/>{notice && <p role="status" className="rounded-lg bg-emerald-50 p-3 text-sm text-emerald-900">{notice}</p>}
    {id ? <DetailLoader key={id + ":" + (mode ?? "")} id={id} mode={mode} back={back} view={() => setParams({id})} changeMode={next => {setError(""); setNotice(""); setParams({id,mode:next});}} commit={op => void submit(op)}/> : mode === "new" ? <BillingEditor back={back} commit={op => void submit(op)}/> : mode === "individual" ? <><div><Button variant="outline" onClick={back}>Back to Billing Centre</Button></div><BillingList create={() => {setError("");setNotice("");setParams({mode:"new"});}} view={next => {setError("");setNotice("");setParams({id:next});}}/></> : <BillingCentre onIndividual={() => setParams({mode:"individual"})} onStatement={next => setParams({id:next})}/>}
  </div>;
}
