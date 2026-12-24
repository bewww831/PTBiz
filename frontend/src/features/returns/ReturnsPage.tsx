import { useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Eye, Plus, RefreshCw } from "lucide-react";
import { useSearchParams } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useDebounce } from "@/hooks/useDebounce";
import { getInvoices } from "@/services/invoice.service";
import { cancelSalesReturn, getSalesReturn, getSalesReturns } from "@/services/salesReturn.service";
import type { ReturnStatus } from "@/types/salesReturn";
import { getApiErrorMessage } from "@/utils/apiError";
import ReturnCreateForm from "./ReturnCreateForm";
import ReturnPdfActions from "./ReturnPdfActions";
import { dateLabel, money } from "./returnUtils";

const SIZE = 25;
const panel = "rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5";
const primary = "bg-[#163653] text-white hover:bg-[#20496D]";
const field = "min-h-9 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900";

function Status({ status }: { status: ReturnStatus }) {
  return <span className={status === "issued" ? "rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-800" : "rounded-full bg-red-50 px-2.5 py-1 text-xs font-medium text-red-800"}>{status === "issued" ? "Issued" : "Cancelled"}</span>;
}

function Pagination({ page, hasNext, busy, onPage }: {
  page: number; hasNext: boolean; busy: boolean; onPage: (page: number) => void;
}) {
  return <div className="mt-4 flex flex-wrap items-center justify-between gap-2">
    <p className="text-sm text-slate-500">Page {page + 1}</p>
    <div className="flex gap-2">
      <Button variant="outline" disabled={busy || page === 0} onClick={() => onPage(page - 1)}>Previous</Button>
      <Button variant="outline" disabled={busy || !hasNext} onClick={() => onPage(page + 1)}>Next</Button>
    </div>
  </div>;
}

function InvoicePicker({ onBack, onSelect }: { onBack: () => void; onSelect: (id: string) => void }) {
  const [search, setSearch] = useState("");
  const term = useDebounce(search, 300);
  const [page, setPage] = useState(0);
  const list = useQuery({
    queryKey: ["invoices", "return-picker", term, page],
    queryFn: () => getInvoices({ status: "issued", search: term || undefined, skip: page * SIZE, limit: SIZE + 1 }),
    enabled: term === search,
  });
  const rows = list.data?.slice(0, SIZE) ?? [];
  return <div className="space-y-4">
    <Button variant="outline" onClick={onBack}><ArrowLeft className="h-4 w-4"/> Returns</Button>
    <section className={panel}>
      <h1 className="text-xl font-semibold text-[#163653]">Select an issued invoice</h1>
      <Input className="my-4 max-w-md" placeholder="Invoice number or customer" aria-label="Search invoices" value={search} maxLength={255} onChange={e => { setSearch(e.target.value); setPage(0); }}/>
      {term !== search || list.isPending ? <p className="py-6 text-sm text-slate-500">Loading invoices...</p>
        : list.isError ? <p role="alert" className="text-sm text-red-700">{getApiErrorMessage(list.error)}</p>
        : <>
          <div className="overflow-x-auto"><table className="w-full min-w-[620px] text-left text-sm">
            <thead className="bg-slate-50 text-xs text-slate-600"><tr><th className="p-3">Invoice no.</th><th className="p-3">Customer</th><th className="p-3">Date</th><th className="p-3 text-right">Original total (฿)</th><th className="p-3">Action</th></tr></thead>
            <tbody>{rows.map(i => <tr key={i.id} className="border-b border-slate-100"><td className="p-3 font-medium">{i.invoice_number}</td><td className="p-3">{i.customer_snapshot.name}</td><td className="p-3">{dateLabel(i.invoice_date)}</td><td className="p-3 text-right">{money(i.total_amount)}</td><td className="p-3"><Button size="sm" variant="outline" onClick={() => onSelect(i.id)}>Select invoice</Button></td></tr>)}
            {rows.length === 0 && <tr><td colSpan={5} className="p-8 text-center text-slate-500">No issued invoices found.</td></tr>}</tbody>
          </table></div>
          <Pagination page={page} hasNext={(list.data?.length ?? 0) > SIZE} busy={list.isFetching} onPage={setPage}/>
        </>}
    </section>
  </div>;
}

function ReturnDetail({ id, onBack, onAnother }: { id: string; onBack: () => void; onAnother: (id: string) => void }) {
  const qc = useQueryClient();
  const lock = useRef(false);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const detail = useQuery({ queryKey: ["sales-returns", "detail", id], queryFn: () => getSalesReturn(id) });
  const r = detail.data;
  async function cancel() {
    if (!r || r.status !== "issued" || !reason.trim() || lock.current) return;
    if (!window.confirm("Cancel this return and reverse its credit? The original document will remain in the history.")) return;
    lock.current = true; setBusy(true); setError("");
    try {
      const result = await cancelSalesReturn(id, reason.trim());
      qc.setQueryData(["sales-returns", "detail", id], result);
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["sales-returns"] }),
        qc.invalidateQueries({ queryKey: ["receivables"] }),
      ]);
    } catch (err) {
      setError(getApiErrorMessage(err));
      void detail.refetch();
    } finally { lock.current = false; setBusy(false); }
  }
  return <div className="space-y-4">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <Button variant="outline" disabled={busy} onClick={onBack}><ArrowLeft className="h-4 w-4"/> Returns</Button>
      <Button variant="outline" disabled={busy || detail.isFetching} onClick={() => void detail.refetch()}><RefreshCw className="h-4 w-4"/> Refresh</Button>
    </div>
    {detail.isError ? <p role="alert" className={panel}>{getApiErrorMessage(detail.error)}</p> : !r ? <p className={panel}>Loading return...</p> : <>
      <section className={panel}>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div><h1 className="text-xl font-semibold text-[#163653]">{r.return_number} <Status status={r.status}/></h1><p className="mt-1 text-sm text-slate-500">Return document / ใบรับคืนสินค้า</p></div>
          <div className="text-right"><p className="text-sm text-slate-500">{r.status === "cancelled" ? "Cancelled credit" : "Return credit"}</p><strong className="text-2xl text-[#163653]">฿{money(r.total_amount)}</strong></div>
        </div>
        <dl className="mt-4 grid gap-4 border-t pt-4 text-sm sm:grid-cols-3">
          <div><dt className="text-xs text-slate-500">Invoice</dt><dd>{r.invoice_number}</dd></div>
          <div><dt className="text-xs text-slate-500">Customer</dt><dd>{r.customer_name}</dd><dd className="text-xs text-slate-500">{r.customer_code}</dd></div>
          <div><dt className="text-xs text-slate-500">Return date</dt><dd>{dateLabel(r.return_date)}</dd></div>
          <div className="sm:col-span-3"><dt className="text-xs text-slate-500">Reason</dt><dd className="whitespace-pre-wrap break-words">{r.reason}</dd></div>
          {r.notes && <div className="sm:col-span-3"><dt className="text-xs text-slate-500">Notes</dt><dd className="whitespace-pre-wrap break-words">{r.notes}</dd></div>}
        </dl>
        {r.status === "cancelled" && <div className="mt-4 rounded-lg bg-red-50 p-3 text-sm text-red-800"><p className="font-medium">Cancelled — no active credit</p>{r.cancelled_at && <p>{new Date(r.cancelled_at).toLocaleString("en-GB", { timeZone: "Asia/Bangkok" })}</p>}<p className="whitespace-pre-wrap break-words">{r.cancellation_reason}</p></div>}
      </section>
      <ReturnPdfActions returnId={r.id} returnNumber={r.return_number} />
      <section className={panel}><h2 className="font-semibold text-[#163653]">Returned items</h2>
        <div className="mt-3 overflow-x-auto"><table className="w-full min-w-[700px] text-left text-sm">
          <thead className="bg-slate-50 text-xs text-slate-600"><tr><th className="p-3">Invoice line / Item</th><th className="p-3">Return qty</th><th className="p-3 text-right">Unit price</th><th className="p-3 text-right">Subtotal</th><th className="p-3 text-right">Discount</th><th className="p-3 text-right">VAT</th><th className="p-3 text-right">Credit</th></tr></thead>
          <tbody>{r.items.map(i => <tr key={i.id} className="border-b border-slate-100"><td className="p-3"><p>{i.original_line_number}. {i.item_name}</p><p className="text-xs text-slate-500">{i.item_code ?? "Manual service"} {i.packaging_code}</p></td><td className="p-3">{i.quantity} {i.unit_name}</td><td className="p-3 text-right">{money(i.unit_price)}</td><td className="p-3 text-right">{money(i.line_subtotal)}</td><td className="p-3 text-right">{money(i.allocated_discount)}</td><td className="p-3 text-right">{money(i.allocated_tax)}</td><td className="p-3 text-right font-medium">{money(i.line_total)}</td></tr>)}</tbody>
        </table></div>
        <dl className="ml-auto mt-4 max-w-sm space-y-2 text-sm">
          <div className="flex justify-between"><dt>Subtotal</dt><dd>฿{money(r.subtotal)}</dd></div>
          <div className="flex justify-between"><dt>Discount</dt><dd>−฿{money(r.discount_amount)}</dd></div>
          <div className="flex justify-between"><dt>VAT</dt><dd>฿{money(r.tax_amount)}</dd></div>
          <div className="flex justify-between rounded-lg bg-slate-100 p-3 font-semibold"><dt>Document total</dt><dd>฿{money(r.total_amount)}</dd></div>
        </dl>
      </section>
      <section className={panel}>
        <Button variant="outline" disabled={busy} onClick={() => onAnother(r.invoice_id)}>View available invoice quantities</Button>
        {r.status === "issued" && <div className="mt-4 space-y-3 border-t pt-4">
          <h2 className="font-medium text-red-800">Cancel return</h2>
          <p className="text-sm text-slate-600">Cancellation restores the returned quantity and reverses the credit. It does not delete this record.</p>
          <label className="block space-y-1 text-sm">Cancellation reason<textarea className={field} rows={2} maxLength={1000} disabled={busy} value={reason} onChange={e => setReason(e.target.value)}/></label>
          <Button variant="outline" className="border-red-300 text-red-800 hover:bg-red-50" disabled={busy || !reason.trim()} onClick={() => void cancel()}>{busy ? "Cancelling..." : "Cancel return"}</Button>
        </div>}
        {error && <p role="alert" className="mt-3 text-sm text-red-700">{error}</p>}
      </section>
    </>}
  </div>;
}

function ReturnList({ invoiceFilter, onClearInvoice, onCreate, onView }: {
  invoiceFilter: string; onClearInvoice: () => void; onCreate: () => void; onView: (id: string) => void;
}) {
  const [search, setSearch] = useState("");
  const term = useDebounce(search, 300);
  const [status, setStatus] = useState<ReturnStatus | "">("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [page, setPage] = useState(0);
  const dateValid = !from || !to || from <= to;
  const query = useQuery({
    queryKey: ["sales-returns", "list", invoiceFilter, term, status, from, to, page],
    queryFn: () => getSalesReturns({ invoice_id: invoiceFilter || undefined, search: term || undefined, status: status || undefined, date_from: from || undefined, date_to: to || undefined, skip: page * SIZE, limit: SIZE + 1 }),
    enabled: dateValid && term === search,
  });
  const rows = query.data?.slice(0, SIZE) ?? [];
  return <div className="space-y-4 text-slate-900">
    <header className="flex flex-wrap items-center justify-between gap-3">
      <div><h1 className="text-2xl font-semibold text-[#163653]">Returns</h1><p className="text-sm text-slate-600">ใบรับคืนสินค้า</p></div>
      <div className="flex gap-2"><Button variant="outline" disabled={!dateValid || term !== search || query.isFetching} onClick={() => void query.refetch()}><RefreshCw className="h-4 w-4"/> Refresh</Button><Button className={primary} onClick={onCreate}><Plus className="h-4 w-4"/> Create Return</Button></div>
    </header>
    <section className={panel}>
      {invoiceFilter && <div className="mb-3 flex items-center justify-between gap-2 rounded bg-blue-50 p-2 text-sm"><span>Showing returns for the selected invoice</span><Button size="sm" variant="outline" onClick={onClearInvoice}>Show all invoices</Button></div>}
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <label className="space-y-1 text-sm">Search<Input placeholder="Return no., invoice or customer" value={search} maxLength={255} onChange={e => { setSearch(e.target.value); setPage(0); }}/></label>
        <label className="space-y-1 text-sm">Status<select className={field} value={status} onChange={e => { setStatus(e.target.value as ReturnStatus | ""); setPage(0); }}><option value="">All statuses</option><option value="issued">Issued</option><option value="cancelled">Cancelled</option></select></label>
        <label className="space-y-1 text-sm">From date<Input type="date" value={from} onChange={e => { setFrom(e.target.value); setPage(0); }}/></label>
        <label className="space-y-1 text-sm">To date<Input type="date" value={to} onChange={e => { setTo(e.target.value); setPage(0); }}/></label>
      </div>
      <div className="mt-3 flex justify-end"><Button size="sm" variant="outline" onClick={() => { setSearch(""); setStatus(""); setFrom(""); setTo(""); setPage(0); }}>Clear filters</Button></div>
      {!dateValid ? <p role="alert" className="mt-4 text-sm text-red-700">From date must not be after to date.</p> : term !== search || query.isPending ? <p className="py-8 text-center text-sm text-slate-500">Loading returns...</p> : query.isError ? <p role="alert" className="mt-4 text-sm text-red-700">{getApiErrorMessage(query.error)}</p> : <>
        <div className="mt-4 overflow-x-auto"><table className="w-full min-w-[820px] text-left text-sm">
          <thead className="bg-slate-50 text-xs text-slate-600"><tr><th className="p-3">Return no.</th><th className="p-3">Invoice no.</th><th className="p-3">Customer</th><th className="p-3">Return date</th><th className="p-3 text-right">Document total (฿)</th><th className="p-3">Status</th><th className="p-3">Action</th></tr></thead>
          <tbody>{rows.map(r => <tr key={r.id} className="border-b border-slate-100"><td className="p-3 font-medium text-[#163653]">{r.return_number}</td><td className="p-3">{r.invoice_number}</td><td className="p-3">{r.customer_name}</td><td className="p-3">{dateLabel(r.return_date)}</td><td className="p-3 text-right font-medium">{money(r.total_amount)}</td><td className="p-3"><Status status={r.status}/></td><td className="p-3"><Button variant="outline" size="sm" onClick={() => onView(r.id)}><Eye className="h-4 w-4"/> View</Button></td></tr>)}
          {rows.length === 0 && <tr><td colSpan={7} className="p-8 text-center text-slate-500">No returns found.</td></tr>}</tbody>
        </table></div>
        <Pagination page={page} hasNext={(query.data?.length ?? 0) > SIZE} busy={query.isFetching} onPage={setPage}/>
      </>}
    </section>
  </div>;
}

export default function ReturnsPage() {
  const [params, setParams] = useSearchParams();
  const id = params.get("returnId");
  const invoice = params.get("invoice");
  const filter = params.get("invoiceFilter") ?? "";
  const back = () => setParams(filter ? { invoiceFilter: filter } : {});
  const create = (invoiceId: string) => setParams({ invoice: invoiceId, ...(filter ? { invoiceFilter: filter } : {}) });
  const view = (returnId: string) => setParams({ returnId, ...(filter ? { invoiceFilter: filter } : {}) });
  if (id) return <ReturnDetail key={id} id={id} onBack={back} onAnother={create}/>;
  if (invoice) return <ReturnCreateForm key={invoice} invoiceId={invoice} onBack={back} onCreated={view}/>;
  if (params.get("create") === "1") return <InvoicePicker onBack={back} onSelect={create}/>;
  return <ReturnList key={filter} invoiceFilter={filter} onClearInvoice={() => setParams({})} onCreate={() => setParams({ create: "1", ...(filter ? { invoiceFilter: filter } : {}) })} onView={view}/>;
}
