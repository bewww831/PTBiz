import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { RefreshCw } from "lucide-react";
import api from "@/services/api";
import { getApiErrorMessage } from "@/utils/apiError";
import { todayBangkok } from "@/features/returns/returnUtils";
import SystemStatus from "./SystemStatus";

interface SalesTotals {
  sales: string;
  returns: string;
  net_sales: string;
  invoice_count: number;
  return_count: number;
}
interface Trend extends SalesTotals { period: string }
interface Salesman extends SalesTotals {
  salesman_id: string | null;
  name: string;
  region: string | null;
}
interface Product { product_id: string; code: string | null; name: string; net_sales: string }
interface Summary {
  date_from: string;
  date_to: string;
  calculated_at: string;
  balance_as_of: string;
  trend_granularity: "day" | "month";
  totals: SalesTotals;
  payments_received: string;
  payment_count: number;
  outstanding: string;
  overdue: string;
  outstanding_invoice_count: number;
  overdue_invoice_count: number;
  commission: string;
  pending_legacy_count: number;
  trend: Trend[];
  salesmen: Salesman[];
  top_products: Product[];
}
type Range = { from: string; to: string };
const panel = "min-w-0 rounded-xl border border-slate-200 bg-white p-4 shadow-sm";
const field = "rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900";
const button = "rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-medium hover:bg-slate-50 disabled:opacity-50";

function dates(preset: string): Range {
  const [year, month] = todayBangkok().split("-").map(Number);
  const iso = (d: Date) => d.toISOString().slice(0, 10);
  if (preset === "year") return { from: year + "-01-01", to: year + "-12-31" };
  const offset = preset === "last" ? -1 : 0;
  return {
    from: iso(new Date(Date.UTC(year, month - 1 + offset, 1))),
    to: iso(new Date(Date.UTC(year, month + offset, 0))),
  };
}

function cash(value: string) {
  // Keep exact satang strings; Number is used only for visual bar widths.
  const [whole, fractional = ""] = value.split(".");
  const sign = whole.startsWith("-") ? "-" : "";
  const digits = whole.replace("-", "").replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  return sign + "฿" + digits + "." + fractional.padEnd(2, "0");
}

function Metric({ label, value, note, path }: {
  label: string; value: string; note: string; path: string;
}) {
  return <Link to={path} className={panel + " block hover:border-slate-400 focus-visible:outline-2"}>
    <p className="text-sm font-medium text-slate-600">{label}</p>
    <p className="mt-2 break-words text-xl font-semibold tabular-nums text-[#163653]">{cash(value)}</p>
    <p className="mt-2 text-xs text-slate-500">{note}</p>
  </Link>;
}

function TrendChart({ rows, granularity }: { rows: Trend[]; granularity: string }) {
  const max = Math.max(1, ...rows.map(r => Math.abs(Number(r.net_sales))));
  return <section className={panel}>
    <h2 className="text-base font-semibold">Net sales trend</h2>
    <p className="mt-1 text-xs text-slate-500">VAT excluded · {granularity === "day" ? "Daily" : "Monthly"} · red indicates negative net sales</p>
    <div className="mt-4 max-h-[420px] space-y-2 overflow-y-auto">
      {rows.map(row => {
        const value = Number(row.net_sales);
        return <div key={row.period} className="grid grid-cols-[5rem_minmax(0,1fr)] items-center gap-2 text-xs sm:grid-cols-[6rem_minmax(0,1fr)_auto]">
          <span>{granularity === "day" ? row.period : row.period.slice(0, 7)}</span>
          <div className="flex h-3 items-center rounded bg-slate-100" aria-hidden="true">
            <div className={"h-full rounded " + (value < 0 ? "bg-red-500" : "bg-[#163653]")} style={{ width: Math.abs(value) / max * 100 + "%" }} />
          </div>
          <span className="col-start-2 text-right tabular-nums text-slate-700 sm:col-start-auto">{cash(row.net_sales)}</span>
        </div>;
      })}
    </div>
  </section>;
}

function SalesmanTable({ rows }: { rows: Salesman[] }) {
  return <section className={panel}>
    <h2 className="text-base font-semibold">Salesman performance</h2>
    <p className="mt-1 text-xs text-slate-500">Invoice sales less returns, excluding VAT. Direct company is separate.</p>
    <div className="mt-3 overflow-x-auto">
      <table className="w-full min-w-[650px] text-sm">
        <thead className="text-left text-xs text-slate-500"><tr>
          <th className="pb-2">Salesman / region</th><th className="pb-2 text-right">Invoices</th>
          <th className="pb-2 text-right">Sales</th><th className="pb-2 text-right">Returns</th>
          <th className="pb-2 text-right">Net sales</th>
        </tr></thead>
        <tbody>{rows.map(r => <tr key={r.salesman_id || "company"} className="border-t border-slate-100">
          <td className="py-3 pr-3"><div className="font-medium">{r.name}</div>{r.region && <div className="text-xs text-slate-500">{r.region}</div>}</td>
          <td className="text-right tabular-nums">{r.invoice_count}</td>
          <td className="text-right tabular-nums">{cash(r.sales)}</td>
          <td className="text-right tabular-nums">{cash(r.returns)}</td>
          <td className="text-right font-medium tabular-nums">{cash(r.net_sales)}</td>
        </tr>)}</tbody>
      </table>
    </div>
    {!rows.length && <p className="py-5 text-sm text-slate-500">No sales or returns in this period.</p>}
    <Link to="/commissions" className="mt-3 inline-block text-sm font-medium text-[#163653] underline">View commission records</Link>
  </section>;
}

export default function DashboardPage() {
  const [preset, setPreset] = useState("month");
  const [range, setRange] = useState<Range>(() => dates("month"));
  const days = (Date.parse(range.to) - Date.parse(range.from)) / 86400000;
  const valid = Boolean(range.from && range.to && Number.isFinite(days) && days >= 0 && days <= 365);
  const query = useQuery({
    queryKey: ["dashboard", range.from, range.to],
    queryFn: async () => (await api.get<Summary>("/dashboard/summary", {
      params: { date_from: range.from, date_to: range.to },
    })).data,
    enabled: valid,
    staleTime: 0,
    refetchOnWindowFocus: true,
    refetchOnMount: "always",
  });
  const data = query.data;
  return <div className="space-y-5 text-slate-900">
    <header className="flex flex-wrap items-start justify-between gap-3">
      <div><h1 className="text-2xl font-semibold tracking-tight">Dashboard</h1>
        <p className="mt-1 text-sm text-slate-500">Sales, receivables and business performance</p></div>
      <button className={button + " flex items-center gap-2"} disabled={!valid || query.isFetching} onClick={() => void query.refetch()}>
        <RefreshCw className={"size-4 " + (query.isFetching ? "animate-spin" : "")} /> Refresh
      </button>
    </header>
    <div className={panel + " flex flex-wrap items-end gap-3"}>
      <label className="flex flex-col gap-1 text-xs font-medium">Period
        <select value={preset} className={field} onChange={e => {
          const next = e.target.value;
          setPreset(next);
          if (next !== "custom") setRange(dates(next));
        }}>
          <option value="month">This Month</option><option value="last">Last Month</option>
          <option value="year">This Year</option><option value="custom">Custom</option>
        </select>
      </label>
      <label className="flex flex-col gap-1 text-xs font-medium">From
        <input type="date" className={field} value={range.from} onChange={e => {
          setPreset("custom"); setRange(r => ({ ...r, from: e.target.value }));
        }} />
      </label>
      <label className="flex flex-col gap-1 text-xs font-medium">To
        <input type="date" className={field} value={range.to} onChange={e => {
          setPreset("custom"); setRange(r => ({ ...r, to: e.target.value }));
        }} />
      </label>
    </div>
    {!valid ? <p role="alert" className="text-sm text-red-700">Select a valid range of at most 366 days.</p>
      : query.isError ? <div role="alert" className={panel + " text-red-700"}>
        Unable to load financial data. {getApiErrorMessage(query.error)}
      </div> : !data ? <p className="py-6 text-sm text-slate-500" role="status">Loading dashboard…</p>
      : <>
        <p className="text-xs text-slate-500">Updated {new Date(data.calculated_at).toLocaleString("en-GB", { timeZone: "Asia/Bangkok" })} · Bangkok time</p>
        <h2 className="font-semibold">Selected period</h2>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          <Metric label="Invoice sales" value={data.totals.sales} note={data.totals.invoice_count + " invoices · excluding VAT"} path="/invoices" />
          <Metric label="Returns" value={data.totals.returns} note={data.totals.return_count + " returns · excluding VAT"} path="/returns" />
          <Metric label="Net sales" value={data.totals.net_sales} note="After discounts and returns · excluding VAT" path="/invoices" />
          <Metric label="Payments received" value={data.payments_received} note={data.payment_count + " recorded payments · including any VAT"} path="/payments" />
          <Metric label="Commission" value={data.commission} note="Posted sales commission · excluding VAT · not payouts" path="/commissions" />
        </div>
        {data.pending_legacy_count > 0 && <Link to="/commissions" className="block rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
          {data.pending_legacy_count} historical commission records await review (all dates). View commissions.
        </Link>}
        <h2 className="font-semibold">Current receivables <span className="ml-1 text-xs font-normal text-slate-500">As of {data.balance_as_of} · all dates</span></h2>
        <div className="grid gap-3 sm:grid-cols-2">
          <Metric label="Outstanding" value={data.outstanding} note={data.outstanding_invoice_count + " unpaid or partially paid invoices"} path="/receivables" />
          <Metric label="Overdue" value={data.overdue} note={data.overdue_invoice_count + " overdue invoices · included in outstanding"} path="/receivables" />
        </div>
        <div className="grid gap-4 xl:grid-cols-2">
          <TrendChart rows={data.trend} granularity={data.trend_granularity} />
          <section className={panel}>
            <h2 className="text-base font-semibold">Top products by net sales</h2>
            <p className="mt-1 text-xs text-slate-500">Catalog products only · excluding VAT · all packaging units combined by revenue</p>
            <div className="mt-3 divide-y divide-slate-100">
              {data.top_products.map(p => <div key={p.product_id} className="flex items-start justify-between gap-3 py-3 text-sm">
                <div className="min-w-0 break-words"><div className="font-medium">{p.name}</div><div className="text-xs text-slate-500">{p.code}</div></div>
                <span className="shrink-0 tabular-nums">{cash(p.net_sales)}</span>
              </div>)}
              {!data.top_products.length && <p className="py-5 text-sm text-slate-500">No catalog product sales or returns in this period.</p>}
            </div>
          </section>
        </div>
        <SalesmanTable rows={data.salesmen} />
        <p className="text-xs text-slate-500">Sales and returns use their document dates and current issued status. Payments use receipt dates. Commission uses ledger posting dates. These are operational totals, not a historical accounting snapshot.</p>
      </>}
    <SystemStatus />
  </div>;
}
