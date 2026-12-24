import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { getCommissionReport } from "@/services/commission.service";
import type { CommissionReport, CommissionTotals } from "@/types/commission";
import { getApiErrorMessage } from "@/utils/apiError";
import { dateLabel, money, todayBangkok } from "@/features/returns/returnUtils";
import CommissionPdfActions from "./CommissionPdfActions";

const PAGE_SIZE = 25;
const panel = "rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5";
const field = "min-h-9 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900";
const primary = "bg-[#163653] text-white hover:bg-[#20496D]";
const fresh = { staleTime: 0, refetchOnMount: "always" as const, refetchOnWindowFocus: true };
const currency = (value: string) => "฿" + money(value);

function monthRange(offset = 0) {
  const [year, month] = todayBangkok().split("-").map(Number);
  const monthStart = new Date(Date.UTC(year, month - 1 + offset, 1));
  const monthEnd = new Date(Date.UTC(year, month + offset, 0));
  return { from: monthStart.toISOString().slice(0, 10), to: monthEnd.toISOString().slice(0, 10) };
}

function rateLabel(rate: string) {
  return (rate.includes(".") ? rate.replace(/0+$/, "").replace(/\.$/, "") : rate) + "%";
}

function SummaryCards({ totals }: { totals: CommissionTotals }) {
  const cards = [
    { label: "Original sales (excl. VAT)", value: currency(totals.original_sales_ex_vat) },
    { label: "Returns (excl. VAT)", value: currency(totals.returned_sales_ex_vat) },
    { label: "Net sales (excl. VAT)", value: currency(totals.net_sales_ex_vat) },
    { label: "Calculated commission", value: currency(totals.commission_amount), accent: true },
  ];
  return <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
    {cards.map(card => <div key={card.label} className={card.accent ? "rounded-xl bg-[#163653] p-4 text-white shadow-sm" : panel}>
      <p className={card.accent ? "text-sm text-slate-200" : "text-sm text-slate-600"}>{card.label}</p>
      <p className="mt-2 break-all text-xl font-semibold tabular-nums">{card.value}</p>
    </div>)}
  </div>;
}

function ReportTables({ report, selected, onSelect, page, onPage, busy }: {
  report: CommissionReport;
  selected: string;
  onSelect: (id: string) => void;
  page: number;
  onPage: (page: number) => void;
  busy: boolean;
}) {
  const navigate = useNavigate();
  const dateTime = new Intl.DateTimeFormat("en-GB", {
    dateStyle: "short", timeStyle: "short", timeZone: "Asia/Bangkok",
  }).format(new Date(report.calculated_at));
  return <>
    <SummaryCards totals={report.totals}/>
    <CommissionPdfActions key={report.date_from + ":" + report.date_to + ":" + (report.salesman_id ?? "")} dateFrom={report.date_from} dateTo={report.date_to} salesmanId={report.salesman_id ?? undefined} disabled={busy || report.totals.invoice_count > 500}/>
    {report.totals.invoice_count > 500 && <p className="text-sm text-amber-800">PDF export supports up to 500 invoices. Narrow the date range or select one salesman to export the complete report.</p>}
    <section className={panel}>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="font-semibold text-[#163653]">Salesman performance</h2>
          <p className="text-sm text-slate-500">{report.salesmen.length} salesmen · {report.totals.invoice_count} invoices</p>
        </div>
        {selected && <Button variant="outline" size="sm" onClick={() => onSelect("")}>Show all salesmen</Button>}
      </div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[810px] text-left text-sm">
          <thead className="bg-slate-50 text-xs text-slate-600">
            <tr>
              <th className="p-3">Salesman</th>
              <th className="p-3">Region</th>
              <th className="p-3 text-right">Invoices</th>
              <th className="p-3 text-right">Sales excl. VAT</th>
              <th className="p-3 text-right">Returns excl. VAT</th>
              <th className="p-3 text-right">Net sales</th>
              <th className="p-3 text-right">Commission</th>
              <th className="p-3"><span className="sr-only">Actions</span></th>
            </tr>
          </thead>
          <tbody>
            {report.salesmen.map(row => <tr className="border-b border-slate-100" key={row.salesman_id}>
              <td className="p-3 font-medium">{row.salesman_name}<div className="text-xs font-normal text-slate-500">{row.salesman_code ?? ""}</div></td>
              <td className="p-3">{row.salesman_region || "—"}</td>
              <td className="p-3 text-right tabular-nums">{row.invoice_count}</td>
              <td className="p-3 text-right tabular-nums">{money(row.original_sales_ex_vat)}</td>
              <td className="p-3 text-right tabular-nums">{money(row.returned_sales_ex_vat)}</td>
              <td className="p-3 text-right tabular-nums">{money(row.net_sales_ex_vat)}</td>
              <td className="p-3 text-right font-semibold tabular-nums text-[#163653]">{money(row.commission_amount)}</td>
              <td className="p-3">{!selected && <Button variant="outline" size="sm" onClick={() => onSelect(row.salesman_id)}>View</Button>}</td>
            </tr>)}
            {!report.salesmen.length && <tr><td colSpan={8} className="p-8 text-center text-slate-500">No eligible issued billing statements for these filters.</td></tr>}
          </tbody>
        </table>
      </div>
    </section>
    <section className={panel}>
      <div className="mb-4">
        <h2 className="font-semibold text-[#163653]">Commission breakdown</h2>
        <p className="text-sm text-slate-500">Rates saved on original invoices. All sales amounts exclude VAT.</p>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[1080px] text-left text-sm">
          <thead className="bg-slate-50 text-xs text-slate-600">
            <tr>
              <th className="p-3">Billing statement</th>
              <th className="p-3">Invoice</th>
              <th className="p-3">Customer</th>
              <th className="p-3">Salesman</th>
              <th className="p-3 text-right">Original sales</th>
              <th className="p-3 text-right">Returns</th>
              <th className="p-3 text-right">Net sales</th>
              <th className="p-3 text-right">Rate</th>
              <th className="p-3 text-right">Commission</th>
            </tr>
          </thead>
          <tbody>
            {report.lines.map(line => <tr key={line.invoice_id} className="border-b border-slate-100">
              <td className="p-3">
                <button type="button" className="font-medium text-blue-800 underline" onClick={() => navigate("/billing-statements?id=" + encodeURIComponent(line.billing_statement_id))}>{line.billing_statement_number}</button>
                <p className="text-xs text-slate-500">{dateLabel(line.billing_date)}</p>
              </td>
              <td className="p-3 font-medium">{line.invoice_number}<p className="text-xs font-normal text-slate-500">{dateLabel(line.invoice_date)}</p></td>
              <td className="p-3">{line.customer_name}<p className="text-xs text-slate-500">{line.customer_code ?? ""}</p></td>
              <td className="p-3">{line.salesman_name}<p className="text-xs text-slate-500">{line.salesman_region ?? ""}</p></td>
              <td className="p-3 text-right tabular-nums">{money(line.original_sales_ex_vat)}</td>
              <td className="p-3 text-right tabular-nums">{money(line.returned_sales_ex_vat)}</td>
              <td className="p-3 text-right tabular-nums">{money(line.net_sales_ex_vat)}</td>
              <td className="p-3 text-right tabular-nums">{rateLabel(line.commission_rate)}</td>
              <td className="p-3 text-right font-semibold tabular-nums text-[#163653]">{money(line.commission_amount)}</td>
            </tr>)}
            {!report.lines.length && <tr><td colSpan={9} className="p-8 text-center text-slate-500">No invoices on this page.</td></tr>}
          </tbody>
        </table>
      </div>
      <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-slate-600">Page {page + 1} · {report.totals.invoice_count} total invoices</p>
        <div className="flex gap-2">
          <Button variant="outline" size="sm" disabled={page === 0 || busy} onClick={() => onPage(page - 1)}>Previous</Button>
          <Button variant="outline" size="sm" disabled={!report.has_more || busy} onClick={() => onPage(page + 1)}>Next</Button>
        </div>
      </div>
      <p className="mt-3 text-xs text-slate-500">Calculated {dateTime} (Thailand time). Totals cover the full filtered period, not just this page.</p>
    </section>
  </>;
}

export default function CommissionsPage() {
  const [range, setRange] = useState(() => monthRange());
  const [salesman, setSalesman] = useState("");
  const [page, setPage] = useState(0);
  const valid = Boolean(range.from && range.to && range.from <= range.to);
  const base = { date_from: range.from, date_to: range.to };
  const filters = { ...base, salesman_id: salesman || undefined, skip: page * PAGE_SIZE, limit: PAGE_SIZE };

  const report = useQuery({
    queryKey: ["commissions", "report", filters],
    queryFn: () => getCommissionReport(filters),
    enabled: valid,
    ...fresh,
  });
  // Only fetch an independent all-salesman option list while filtered.
  // The unfiltered report already contains the complete summary otherwise.
  const options = useQuery({
    queryKey: ["commissions", "salesman-options", base],
    queryFn: () => getCommissionReport({ ...base, skip: 0, limit: 1 }),
    enabled: valid && Boolean(salesman),
    ...fresh,
  });
  const salesmen = salesman ? (options.data?.salesmen ?? report.data?.salesmen ?? []) : (report.data?.salesmen ?? []);
  function changeRange(next: { from: string; to: string }) {
    setRange(next);
    setSalesman("");
    setPage(0);
  }
  function selectSalesman(id: string) {
    setSalesman(id);
    setPage(0);
  }
  function refresh() {
    setPage(0);
    if (page === 0) void report.refetch();
    if (salesman) void options.refetch();
  }

  return <div className="space-y-4 text-slate-900">
    <header className="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h1 className="text-2xl font-semibold text-[#163653]">Commissions</h1>
        <p className="text-sm text-slate-600">รายงานค่าคอมมิชชั่นพนักงานขาย</p>
      </div>
      <Button className={primary} disabled={!valid || report.isFetching} onClick={refresh}>
        <RefreshCw className={report.isFetching ? "mr-2 h-4 w-4 animate-spin" : "mr-2 h-4 w-4"}/>Refresh report
      </Button>
    </header>
    <section className={panel}>
      <div className="mb-4 flex flex-wrap gap-2">
        <Button variant="outline" size="sm" onClick={() => changeRange(monthRange())}>This month</Button>
        <Button variant="outline" size="sm" onClick={() => changeRange(monthRange(-1))}>Last month</Button>
      </div>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        <label className="space-y-1 text-sm">Billing date from
          <Input type="date" value={range.from} onChange={e => changeRange({ ...range, from: e.target.value })}/>
        </label>
        <label className="space-y-1 text-sm">Billing date to
          <Input type="date" value={range.to} onChange={e => changeRange({ ...range, to: e.target.value })}/>
        </label>
        <label className="space-y-1 text-sm">Salesman
          <select className={field} value={salesman} disabled={!valid} onChange={e => selectSalesman(e.target.value)}>
            <option value="">All salesmen</option>
            {salesman && !salesmen.some(s => s.salesman_id === salesman) && <option value={salesman}>Selected salesman</option>}
            {salesmen.map(s => <option value={s.salesman_id} key={s.salesman_id}>{s.salesman_code ? s.salesman_code + " · " : ""}{s.salesman_name}</option>)}
          </select>
        </label>
      </div>
      {salesman && options.isError && <p className="mt-2 text-xs text-amber-700">Could not refresh the complete salesman list. Select All salesmen to reset.</p>}
      <p className="mt-3 text-sm text-slate-600">Issued billing statements only. Commission uses net sales excluding VAT, after returns. This is a live estimate, not a recorded commission payout.</p>
    </section>
    {!valid ? <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-800">Enter a valid billing date range.</p>
      : report.isPending ? <section className={panel}>Loading commission report...</section>
      : report.isError ? <section className={panel}><p role="alert" className="text-sm text-red-800">{getApiErrorMessage(report.error)}</p><Button className="mt-3" variant="outline" onClick={() => void report.refetch()}>Try again</Button></section>
      : <ReportTables report={report.data} selected={salesman} onSelect={selectSalesman} page={page} onPage={setPage} busy={report.isFetching}/>
    }
  </div>;
}
