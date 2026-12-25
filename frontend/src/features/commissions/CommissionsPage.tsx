import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import api from "@/services/api";
import { getCommissionReport } from "@/services/commission.service";
import type { CommissionLine } from "@/types/commission";
import { getApiErrorMessage } from "@/utils/apiError";
import { dateLabel, money, todayBangkok } from "@/features/returns/returnUtils";
import CommissionPdfActions from "./CommissionPdfActions";

const panel = "rounded-xl border border-slate-200 bg-white p-4 shadow-sm";
const field = "w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm";
const pageSize = 100;
const labels: Record<string, string> = {
  sale: "Sale", legacy: "Opening balance", return: "Return",
  return_cancel: "Return reversal", invoice_cancel: "Invoice cancellation",
};
const currency = (value: string) => "฿" + money(value);

function rangeFor(preset: string) {
  const [year, month] = todayBangkok().split("-").map(Number);
  const iso = (d: Date) => d.toISOString().slice(0, 10);
  if (preset === "year") return { from: year + "-01-01", to: year + "-12-31" };
  const offset = preset === "last" ? -1 : 0;
  return { from: iso(new Date(Date.UTC(year, month - 1 + offset, 1))),
    to: iso(new Date(Date.UTC(year, month + offset, 0))) };
}

function group<T>(rows: T[], key: (row: T) => string) {
  const result = new Map<string, T[]>();
  for (const row of rows) {
    const id = key(row);
    if (!result.has(id)) result.set(id, []);
    result.get(id)!.push(row);
  }
  return [...result.entries()];
}

function Details({ lines }: { lines: CommissionLine[] }) {
  return <>{group(lines, x => x.batch_number || "Not in a billing batch").map(([batch, entries]) =>
    <details key={batch} className="my-2 rounded border border-slate-200 p-2">
      <summary className="cursor-pointer font-medium">{batch} · {entries.length} entries on this page</summary>
      {group(entries, x => x.customer_id || ((x.customer_code || "") + " " + x.customer_name)).map(([customer, rows]) =>
        <details key={customer} className="ml-3 mt-2 border-l pl-3">
          <summary className="cursor-pointer">{rows[0].customer_code} {rows[0].customer_name}</summary>
          {group(rows, x => x.invoice_id).map(([id, invoiceRows]) => <details key={id} className="ml-3 mt-2 border-l pl-3"><summary className="cursor-pointer">{invoiceRows[0].invoice_number} · {invoiceRows.length} entries</summary>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[700px] text-sm">
              <thead><tr className="text-left text-slate-500">
                <th>Invoice</th><th>Posting date</th><th>Event</th><th className="text-right">Net sales</th>
                <th className="text-right">Rate</th><th className="text-right">Commission</th>
              </tr></thead>
              <tbody>{invoiceRows.map(row => <tr key={row.event_key} className="border-t">
                <td className="py-2">{row.invoice_number}</td><td>{dateLabel(row.billing_date)}</td>
                <td>{labels[row.event_type] || row.event_type}</td>
                <td className="text-right">{money(row.net_sales_ex_vat)}</td>
                <td className="text-right">{row.commission_rate}%</td>
                <td className="text-right">{money(row.commission_amount)}</td>
              </tr>)}</tbody>
            </table>
          </div>
          </details>)}
        </details>)}
    </details>)}</>;
}

interface Baseline {
  invoice_id: string; invoice_number: string; invoice_date: string;
  salesman_name: string; customer_name: string; opening_net: string;
  opening_commission: string; pending_adjustment: string;
}
function BaselinePanel() {
  const client = useQueryClient();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState<Baseline | null>(null);
  const [decision, setDecision] = useState<"" | "include" | "already_accounted">("");
  const [confirmed, setConfirmed] = useState(false);
  const query = useQuery({
    queryKey: ["commissions", "baselines"],
    queryFn: async () => (await api.get<Baseline[]>("/commissions/baselines", { params: { limit: 100 } })).data,
    staleTime: 0,
  });
  async function review() {
    if (!selected || !decision || !confirmed || busy) return;
    setBusy(true); setError("");
    try {
      await api.post("/commissions/baselines/" + selected.invoice_id, { decision, confirmation: "REVIEWED" });
      setSelected(null); setConfirmed(false);
      await client.invalidateQueries({ queryKey: ["commissions"] });
    } catch (e) { setError(getApiErrorMessage(e)); }
    finally { setBusy(false); }
  }
  return <details className={panel}>
    <summary className="cursor-pointer font-semibold">Review historical commission baselines</summary>
    <p className="my-2 text-sm text-slate-600">Review against your old records. No existing invoice earns commission automatically. Select Already accounted only if its opening commission is already included in your records; Include adds it on the review date. Later adjustments are included when reviewed. Decisions cannot be changed here.</p>
    {query.isPending ? <p>Loading...</p> : query.isError ? <p role="alert">{getApiErrorMessage(query.error)}</p> :
      <div className="space-y-2">{query.data.map(row => <div key={row.invoice_id} className="flex flex-wrap items-center justify-between gap-2 border-b py-2">
        <div><p className="font-medium">{row.invoice_number} · {row.salesman_name}</p>
          <p className="text-sm">{row.customer_name} · {dateLabel(row.invoice_date)} · Opening commission {currency(row.opening_commission)} · Later adjustments {currency(row.pending_adjustment)}</p></div>
        <Button variant="outline" disabled={busy} onClick={() => {setSelected(row); setConfirmed(false); setDecision("");}}>Review</Button>
      </div>)}{!query.data.length && <p>No pending invoices.</p>}</div>}
    {selected && <section className="mt-4 space-y-3 rounded border border-amber-300 bg-amber-50 p-3">
      <p className="font-medium">Review {selected.invoice_number}</p>
      <select className={field} value={decision} disabled={busy} onChange={e => {setDecision(e.target.value as typeof decision);setConfirmed(false);}}>
        <option value="" disabled>Choose a decision</option>
        <option value="already_accounted">Already accounted — exclude opening amount</option>
        <option value="include">Include opening amount in today's report</option>
      </select>
      <label className="flex gap-2 text-sm"><input type="checkbox" checked={confirmed} disabled={busy} onChange={e => setConfirmed(e.target.checked)}/>I checked the historical records and confirm this irreversible classification.</label>
      <Button disabled={!decision || !confirmed || busy} onClick={() => void review()}>Confirm review</Button>
      <Button variant="outline" disabled={busy} onClick={() => setSelected(null)}>Cancel</Button>
    </section>}
    {error && <p role="alert" className="text-red-700">{error}</p>}
  </details>;
}

export default function CommissionsPage() {
  const [preset, setPreset] = useState("month");
  const [range, setRange] = useState(() => rangeFor("month"));
  const [salesman, setSalesman] = useState("");
  const [page, setPage] = useState(0);
  const valid = Boolean(range.from && range.to && range.from <= range.to);
  const base = { date_from: range.from, date_to: range.to };
  const filters = { ...base, salesman_id: salesman || undefined, skip: page * pageSize, limit: pageSize };
  const report = useQuery({ queryKey: ["commissions", "report", filters], queryFn: () => getCommissionReport(filters), enabled: valid, staleTime: 0 });
  const options = useQuery({ queryKey: ["commissions", "options", base], queryFn: () => getCommissionReport({ ...base, skip: 0, limit: 1 }), enabled: valid && !!salesman, staleTime: 0 });
  const data = report.data;
  const salesmen = salesman ? options.data?.salesmen ?? data?.salesmen ?? [] : data?.salesmen ?? [];
  function changePreset(value: string) { setPreset(value); setPage(0); if (value !== "custom") setRange(rangeFor(value)); }
  return <div className="space-y-4 text-slate-900">
    <header><h1 className="text-2xl font-semibold text-[#163653]">Commissions</h1><p className="text-sm text-slate-600">รายงานค่าคอมมิชชั่นพนักงานขาย</p></header>
    <section className={panel}>
      <div className="grid gap-3 md:grid-cols-4">
        <label>Period<select className={field} value={preset} onChange={e => changePreset(e.target.value)}>
          <option value="month">This month</option><option value="last">Last month</option><option value="year">This year</option><option value="custom">Custom range</option>
        </select></label>
        <label>From<Input type="date" value={range.from} onChange={e => {setPreset("custom");setRange({...range,from:e.target.value});setPage(0);}}/></label>
        <label>To<Input type="date" value={range.to} onChange={e => {setPreset("custom");setRange({...range,to:e.target.value});setPage(0);}}/></label>
        <label>Salesman<select className={field} value={salesman} onChange={e => {setSalesman(e.target.value);setPage(0);}}>
          <option value="">All salesmen</option>
          {salesman && !salesmen.some(x=>x.salesman_id===salesman) && <option value={salesman}>Selected salesman</option>}
          {salesmen.map(s => <option key={s.salesman_id} value={s.salesman_id}>{s.salesman_name}</option>)}
        </select></label>
      </div>
      <p className="mt-2 text-sm text-slate-600">Posting date: invoice issue date or return/adjustment date. The first confirmed batch is a reference only. Payments never affect commission.</p>
      <Button variant="outline" className="mt-3" disabled={!valid || report.isFetching} onClick={() => {void report.refetch(); if(salesman) void options.refetch();}}>Refresh</Button>
    </section>
    <BaselinePanel/>
    {!valid ? <p role="alert">Choose a valid date range.</p> : report.isPending ? <p>Loading...</p> : report.isError ? <p role="alert">{getApiErrorMessage(report.error)}</p> : data && <>
      {!!data.pending_legacy_count && <p role="alert" className="rounded bg-amber-50 p-3 text-amber-900">{data.pending_legacy_count} historical invoices awaiting review are excluded from these figures.</p>}
      <div className="grid gap-3 md:grid-cols-2">
        <div className={panel}>Eligible net sales (excl. VAT)<p className="text-2xl font-semibold">{currency(data.totals.net_sales_ex_vat)}</p></div>
        <div className="rounded-xl bg-[#163653] p-4 text-white">Commission<p className="text-2xl font-semibold">{currency(data.totals.commission_amount)}</p></div>
      </div>
      <CommissionPdfActions dateFrom={range.from} dateTo={range.to} salesmanId={salesman || undefined} disabled={report.isFetching || data.totals.invoice_count > 500}/>
      {data.totals.invoice_count > 500 && <p>Narrow the date range or select one salesman for PDF export (500 entries maximum).</p>}
      <section className={panel}>
        <h2 className="mb-3 font-semibold">Salesmen · full period totals</h2>
        {data.salesmen.map(s => <details key={s.salesman_id} className="mb-3 rounded border p-3">
          <summary className="cursor-pointer"><strong>{s.salesman_name}</strong> · {s.salesman_region || "—"} · {currency(s.net_sales_ex_vat)} sales · <strong>{currency(s.commission_amount)} commission</strong></summary>
          <Details lines={data.lines.filter(x => x.salesman_id === s.salesman_id)}/>
          {!data.lines.some(x => x.salesman_id === s.salesman_id) && <p className="text-sm text-slate-500">No entries for this salesman on this page.</p>}
          {!salesman && <Button variant="outline" size="sm" onClick={() => {setSalesman(s.salesman_id);setPage(0);}}>View this salesman only</Button>}
        </details>)}
        {!data.salesmen.length && <p>No eligible ledger entries for this period.</p>}
        <div className="flex items-center justify-between gap-2"><span>Page {page+1} · {data.totals.invoice_count} entries</span>
          <div className="flex gap-2"><Button variant="outline" disabled={!page || report.isFetching} onClick={() => setPage(page-1)}>Previous</Button>
          <Button variant="outline" disabled={!data.has_more || report.isFetching} onClick={() => setPage(page+1)}>Next</Button></div>
        </div>
      </section>
    </>}
  </div>;
}
