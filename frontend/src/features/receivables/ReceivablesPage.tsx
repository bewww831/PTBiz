import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { RefreshCw, Wallet } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useDebounce } from "@/hooks/useDebounce";
import { getReceivables } from "@/services/payment.service";
import { getApiErrorMessage } from "@/utils/apiError";
import { dateLabel, money } from "@/features/returns/returnUtils";
import ReceivableBadge from "./ReceivableBadge";

const SIZE = 25;
const panel = "rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5";
type Filter = "outstanding" | "all" | "overdue";
export default function ReceivablesPage() {
  const navigate = useNavigate();
  const [search, setSearch] = useState("");
  const term = useDebounce(search, 300);
  const [filter, setFilter] = useState<Filter>("outstanding");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [page, setPage] = useState(0);
  const dateValid = !from || !to || from <= to;
  const list = useQuery({
    queryKey: ["receivables", "list", term, filter, from, to, page],
    queryFn: () => getReceivables({
      search: term || undefined, date_from: from || undefined, date_to: to || undefined,
      outstanding_only: filter !== "all", overdue_only: filter === "overdue",
      skip: page * SIZE, limit: SIZE + 1,
    }),
    enabled: dateValid && term === search,
  });
  const rows = list.data?.slice(0, SIZE) ?? [];
  return <div className="space-y-4 text-slate-900">
    <header className="flex flex-wrap items-center justify-between gap-3">
      <div><h1 className="text-2xl font-semibold text-[#163653]">Outstanding Receivables</h1><p className="text-sm text-slate-600">ลูกหนี้การค้า</p></div>
      <div className="flex gap-2">
        <Button variant="outline" onClick={() => navigate("/payments")}>Payment history</Button>
        <Button variant="outline" disabled={!dateValid || term !== search || list.isFetching} onClick={() => void list.refetch()}><RefreshCw className="h-4 w-4"/> Refresh</Button>
      </div>
    </header>
    <section className={panel}>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <label className="space-y-1 text-sm">Search<Input value={search} maxLength={255} placeholder="Invoice no. or customer" onChange={e => { setSearch(e.target.value); setPage(0); }}/></label>
        <label className="space-y-1 text-sm">Balance status<select className="min-h-9 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm" value={filter} onChange={e => { setFilter(e.target.value as Filter); setPage(0); }}><option value="outstanding">Outstanding only</option><option value="overdue">Overdue only</option><option value="all">All issued invoices</option></select></label>
        <label className="space-y-1 text-sm">Invoice date from<Input type="date" value={from} onChange={e => { setFrom(e.target.value); setPage(0); }}/></label>
        <label className="space-y-1 text-sm">Invoice date to<Input type="date" value={to} onChange={e => { setTo(e.target.value); setPage(0); }}/></label>
      </div>
      <div className="mt-3 flex justify-end"><Button variant="outline" size="sm" onClick={() => { setSearch(""); setFilter("outstanding"); setFrom(""); setTo(""); setPage(0); }}>Clear filters</Button></div>
      {!dateValid ? <p role="alert" className="mt-4 text-sm text-red-700">Start date must not be after end date.</p> : term !== search || list.isPending ? <p className="py-8 text-center text-sm text-slate-500">Loading balances...</p> : list.isError ? <p role="alert" className="mt-4 text-sm text-red-700">{getApiErrorMessage(list.error)}</p> : <>
        <div className="mt-4 overflow-x-auto"><table className="w-full min-w-[1070px] text-left text-sm">
          <thead className="bg-slate-50 text-xs text-slate-600"><tr><th className="p-3">Invoice / customer</th><th className="p-3">Invoice date</th><th className="p-3">Due date</th><th className="p-3 text-right">Original</th><th className="p-3 text-right">Returns</th><th className="p-3 text-right">Adjusted</th><th className="p-3 text-right">Paid</th><th className="p-3 text-right">Outstanding (฿)</th><th className="p-3">Status</th><th className="p-3">Action</th></tr></thead>
          <tbody>{rows.map(r => <tr key={r.invoice_id} className="border-b border-slate-100"><td className="p-3"><p className="font-medium text-[#163653]">{r.invoice_number}</p><p>{r.customer_name}</p><p className="text-xs text-slate-500">{r.customer_code}</p></td><td className="p-3">{dateLabel(r.invoice_date)}</td><td className="p-3">{dateLabel(r.due_date)}</td><td className="p-3 text-right">{money(r.original_total_amount)}</td><td className="p-3 text-right">{money(r.total_returned_amount)}</td><td className="p-3 text-right">{money(r.adjusted_invoice_amount)}</td><td className="p-3 text-right">{money(r.total_paid_amount)}</td><td className="p-3 text-right font-semibold">{money(r.outstanding_amount)}</td><td className="p-3"><ReceivableBadge data={r}/></td><td className="space-y-1 p-3"><Button size="sm" variant="outline" disabled={r.payment_status !== "unpaid" && r.payment_status !== "partially_paid"} onClick={() => navigate("/payments?customerId=" + encodeURIComponent(r.customer_id) + "&invoiceId=" + encodeURIComponent(r.invoice_id))}><Wallet className="h-4 w-4"/> Record payment</Button><Button size="sm" variant="ghost" onClick={() => navigate("/payments?invoiceFilter=" + encodeURIComponent(r.invoice_id))}>History</Button></td></tr>)}
          {rows.length === 0 && <tr><td colSpan={10} className="p-8 text-center text-slate-500">No matching invoices.</td></tr>}</tbody></table></div>
        <div className="mt-4 flex items-center justify-between gap-2"><p className="text-sm text-slate-500">Page {page + 1}</p><div className="flex gap-2"><Button variant="outline" disabled={page === 0 || list.isFetching} onClick={() => setPage(p => p - 1)}>Previous</Button><Button variant="outline" disabled={(list.data?.length ?? 0) <= SIZE || list.isFetching} onClick={() => setPage(p => p + 1)}>Next</Button></div></div>
      </>}
    </section>
  </div>;
}
