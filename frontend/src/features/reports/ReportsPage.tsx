import { useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { isAxiosError } from "axios";
import { Download, FileText, RefreshCw } from "lucide-react";
import api from "@/services/api";
import { getApiErrorMessage } from "@/utils/apiError";
import { todayBangkok } from "@/features/returns/returnUtils";

type Kind = "sales" | "receivables" | "payments" | "returns";
type Group = "date" | "customer" | "salesman" | "product";
type Filters = { kind: Kind; group: Group; date_from: string; date_to: string; search: string };
interface Column { key: string; label: string; kind: "text" | "money" | "integer"; total: boolean }
interface Report {
  kind: Kind; title: string; group: Group; date_from: string | null; date_to: string | null;
  calculated_at: string; balance_as_of: string | null; search: string; note: string;
  columns: Column[]; rows: Record<string, string>[]; totals: Record<string, string>;
}
const panel = "rounded-xl border border-slate-200 bg-white p-4 shadow-sm";
const field = "w-full min-w-0 rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900";
const button = "inline-flex items-center justify-center gap-2 rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-medium hover:bg-slate-50 disabled:opacity-50";
const primary = button + " !border-[#163653] !bg-[#163653] !text-white";
const kinds: { value: Kind; label: string }[] = [
  { value: "sales", label: "Sales" }, { value: "receivables", label: "Receivables & ageing" },
  { value: "payments", label: "Payments" }, { value: "returns", label: "Returns" },
];
function dates(preset: string) {
  const [year, month] = todayBangkok().split("-").map(Number);
  const iso = (x: Date) => x.toISOString().slice(0, 10);
  if (preset === "year") return { date_from: year + "-01-01", date_to: year + "-12-31" };
  const offset = preset === "last" ? -1 : 0;
  return { date_from: iso(new Date(Date.UTC(year, month - 1 + offset, 1))),
    date_to: iso(new Date(Date.UTC(year, month + offset, 0))) };
}
function display(value: string, kind: Column["kind"]) {
  if (kind !== "money") return value;
  const [whole, fraction = ""] = value.split(".");
  return whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",") + "." + fraction.padEnd(2, "0");
}
async function exportError(error: unknown) {
  if (isAxiosError(error) && error.response?.data instanceof Blob) {
    try {
      const body = JSON.parse(await error.response.data.text()) as { detail?: unknown };
      if (typeof body.detail === "string") return body.detail;
    } catch { /* fall through */ }
  }
  return getApiErrorMessage(error);
}
export default function ReportsPage() {
  const [filters, setFilters] = useState<Filters>(() => ({ kind: "sales", group: "date", ...dates("month"), search: "" }));
  const [applied, setApplied] = useState<Filters>(filters);
  const [preset, setPreset] = useState("month");
  const [page, setPage] = useState(0);
  const [busy, setBusy] = useState(false);
  const lock = useRef(false);
  const [error, setError] = useState("");
  const query = useQuery({
    queryKey: ["business-reports", applied],
    queryFn: async () => (await api.get<Report>("/reports/data", { params: applied })).data,
    staleTime: 0, refetchOnWindowFocus: false,
  });
  const dirty = JSON.stringify(filters) !== JSON.stringify(applied);
  const interval = (Date.parse(filters.date_to) - Date.parse(filters.date_from)) / 86400000;
  const valid = Boolean(filters.date_from && filters.date_to && (filters.kind === "receivables" || (interval >= 0 && interval <= 365)));
  const report = query.data;
  const size = 25;
  const visiblePage = Math.max(0, Math.min(page, Math.ceil((report?.rows.length ?? 0) / size) - 1));
  async function download(format: "xlsx" | "pdf") {
    if (lock.current || dirty || !report || query.isFetching || query.isError) return;
    lock.current = true; setBusy(true); setError("");
    try {
      const result = await api.get<Blob>("/reports/export", {
        params: { ...applied, format }, responseType: "blob", timeout: 180_000,
      });
      const mime = format === "pdf" ? "application/pdf" : "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
      if (!result.data.type.includes(mime)) throw new Error("Unexpected export response.");
      const url = URL.createObjectURL(result.data);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = "ptbiz-" + applied.kind + "-" + (report.balance_as_of ?? (applied.date_from + "-" + applied.date_to)) + "." + format;
      document.body.appendChild(anchor); anchor.click(); anchor.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch (err) { setError(await exportError(err)); }
    finally { setBusy(false); lock.current = false; }
  }
  return <div className="space-y-5 text-slate-900">
    <header><h1 className="text-2xl font-semibold text-[#163653]">Reports</h1>
      <p className="mt-1 text-sm text-slate-500">Detailed business records and exports</p></header>
    <form className={panel + " space-y-4"} onSubmit={e => {
      e.preventDefault(); if (!valid || busy) return;
      setPage(0); setError(""); setApplied({ ...filters });
      if (!dirty) void query.refetch();
    }}>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <label className="space-y-1 text-sm font-medium">Report
          <select className={field} value={filters.kind} onChange={e => {
            const kind = e.target.value as Kind;
            setFilters(f => ({ ...f, kind, search: "", ...((!f.date_from || !f.date_to) ? dates("month") : {}) }));
          }}>{kinds.map(k => <option key={k.value} value={k.value}>{k.label}</option>)}</select>
        </label>
        {filters.kind === "sales" && <label className="space-y-1 text-sm font-medium">Group by
          <select className={field} value={filters.group} onChange={e => setFilters(f => ({ ...f, group: e.target.value as Group }))}>
            <option value="date">Date</option><option value="customer">Customer</option>
            <option value="salesman">Salesman</option><option value="product">Product</option>
          </select></label>}
        {filters.kind !== "receivables" && <>
          <label className="space-y-1 text-sm font-medium">Period
            <select className={field} value={preset} onChange={e => {
              setPreset(e.target.value);
              if (e.target.value !== "custom") setFilters(f => ({ ...f, ...dates(e.target.value) }));
            }}><option value="month">This Month</option><option value="last">Last Month</option>
              <option value="year">This Year</option><option value="custom">Custom</option></select>
          </label>
          <label className="space-y-1 text-sm font-medium">From
            <input type="date" className={field} value={filters.date_from} onChange={e => { setPreset("custom"); setFilters(f => ({ ...f, date_from: e.target.value })); }}/>
          </label>
          <label className="space-y-1 text-sm font-medium">To
            <input type="date" className={field} value={filters.date_to} onChange={e => { setPreset("custom"); setFilters(f => ({ ...f, date_to: e.target.value })); }}/>
          </label></>}
        <label className="space-y-1 text-sm font-medium">Search displayed records
          <input type="search" maxLength={255} className={field} value={filters.search} placeholder="Name, code or document number"
            onChange={e => setFilters(f => ({ ...f, search: e.target.value }))}/>
        </label>
      </div>
      {filters.kind === "receivables" && <p className="text-sm text-slate-500">All invoice dates · current outstanding balances, not a historical snapshot.</p>}
      <div className="flex flex-wrap items-center gap-3">
        <button className={primary} type="submit" disabled={!valid || busy}>
          <RefreshCw className={"size-4 " + (query.isFetching ? "animate-spin" : "")}/> Generate report
        </button>
        {!valid && <span role="alert" className="text-sm text-red-700">Select a valid range of up to 366 days.</span>}
        {dirty && <span className="text-sm text-amber-800">Generate the report to apply your changes.</span>}
      </div>
    </form>
    {query.isError ? <p role="alert" className={panel + " text-red-700"}>{getApiErrorMessage(query.error)}</p>
      : !report ? <p role="status" className="py-8 text-sm text-slate-500">Loading report…</p>
      : <section className={panel + " min-w-0 space-y-4"}>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div><h2 className="text-lg font-semibold">{report.title}</h2>
            <p className="mt-1 text-xs text-slate-500">{report.balance_as_of ? "As of " + report.balance_as_of : report.date_from + " – " + report.date_to} · {report.rows.length} rows</p>
            <p className="mt-1 text-xs text-slate-500">{report.note}</p></div>
          <div className="flex flex-wrap gap-2">
            <button className={button} disabled={dirty || busy || query.isFetching} onClick={() => void download("xlsx")}><Download className="size-4"/> Excel</button>
            <button className={button} disabled={dirty || busy || query.isFetching || report.rows.length > 500} onClick={() => void download("pdf")}><FileText className="size-4"/> PDF</button>
          </div>
        </div>
        <p className="text-xs text-slate-500">Exports include all matching rows, not just this page, and use fresh data. PDF limit: 500 rows.</p>
        {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
        <div className="overflow-x-auto">
          <table className="w-full min-w-[600px] text-sm">
            <thead className="bg-slate-50 text-xs text-slate-600"><tr>
              {report.columns.map(c => <th key={c.key} className={"p-3 " + (c.kind === "text" ? "text-left" : "text-right")}>{c.label}</th>)}
            </tr></thead>
            <tbody>{report.rows.slice(visiblePage * size, (visiblePage + 1) * size).map((r, index) => <tr key={visiblePage * size + index} className="border-b border-slate-100">
              {report.columns.map(c => <td key={c.key} className={"p-3 " + (c.kind !== "text" ? "whitespace-nowrap text-right tabular-nums" : "text-left")}>{display(r[c.key], c.kind)}</td>)}
            </tr>)}
            {!report.rows.length && <tr><td className="p-6 text-center text-slate-500" colSpan={report.columns.length}>No matching records.</td></tr>}</tbody>
            <tfoot className="bg-slate-100 font-semibold"><tr>{report.columns.map((c, i) => <td key={c.key} className={"p-3 " + (c.kind !== "text" ? "text-right tabular-nums" : "text-left")}>{c.key in report.totals ? display(report.totals[c.key], c.kind) : i === 0 ? "All matching totals" : ""}</td>)}</tr></tfoot>
          </table>
        </div>
        <div className="flex items-center justify-between gap-3 text-sm">
          <span>Page {visiblePage + 1} of {Math.max(1, Math.ceil(report.rows.length / size))}</span>
          <div className="flex gap-2"><button className={button} disabled={visiblePage === 0} onClick={() => setPage(visiblePage - 1)}>Previous</button>
            <button className={button} disabled={(visiblePage + 1) * size >= report.rows.length} onClick={() => setPage(visiblePage + 1)}>Next</button></div>
        </div>
      </section>}
  </div>;
}
