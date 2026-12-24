import CollectionPdfActions from "./CollectionPdfActions";
import { useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { isAxiosError } from "axios";
import { Button } from "@/components/ui/button";
import { getApiErrorMessage } from "@/utils/apiError";
import { dateLabel, money, newRequestId, todayBangkok } from "@/features/returns/returnUtils";
import { ErrorMessage, Pagination } from "./BillingShared";
import { field, panel, primary } from "./billingUi";
import {
  confirmBillingBatch, getBatchSalesmen, getBillingBatch,
  getBillingBatches, getBillingRun, previewBillingBatch,
} from "@/services/billingBatch.service";
import type {
  BatchConfirm, BatchFilters, BatchPreview, BatchScope, BatchSummary, BillingRun,
} from "@/types/billingBatch";
import {
  clearPending, confirmationPayload, invoiceIds, persistPending, readPending,
  selectionFilters, selectedSubtotal, validDueDate, validFilters,
} from "./billingBatchWorkflow";

import {
  HISTORY_PAGE_SIZE as PAGE, historyQuery, initialHistory, validHistory,
} from "./billingBatchHistory";
import type { BatchHistoryState, HistoryPreset } from "./billingBatchHistory";
const fresh = { staleTime: 0, refetchOnMount: "always" as const };
const currency = (amount: string) => "฿" + money(amount);
const scopes: { value: BatchScope; label: string }[] = [
  { value: "salesman", label: "One salesman" },
  { value: "all_salesmen", label: "All salesmen" },
  { value: "direct", label: "Direct company sales" },
  { value: "company", label: "Entire company" },
];
const heading = "font-semibold text-[#163653]";
const cell = "p-3 align-top";
const numberCell = cell + " text-right tabular-nums whitespace-nowrap";
type Screen = "history" | "new" | "detail" | "run";
type Props = { onIndividual: () => void; onStatement: (id: string) => void };

function initialFilters(): BatchFilters {
  const today = todayBangkok();
  return { scope: "salesman", salesman_id: null, period_start: today.slice(0, 7) + "-01",
    period_end: today, billing_date: today, include_older: true };
}

function owner(row: BatchSummary) {
  return row.salesman_id ? row.salesman_snapshot?.name || row.salesman_id : "Direct company sales";
}

function KindBadge({ kind }: { kind: "new" | "carry_forward" }) {
  return <span className={"inline-block rounded-full px-2 py-1 text-xs font-medium " +
    (kind === "new" ? "bg-blue-50 text-blue-800" : "bg-amber-50 text-amber-900")}>
    {kind === "new" ? "New statement" : "Carry forward"}
  </span>;
}

function PreviewTotals({ preview }: { preview: BatchPreview }) {
  return <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
    <div className={panel}><p className="text-sm text-slate-600">Customers / invoices</p>
      <p className="mt-1 text-xl font-semibold">{preview.customer_count} / {preview.invoice_count}</p></div>
    <div className={panel}><p className="text-sm text-slate-600">New billing ({preview.new_count} invoices)</p>
      <p className="mt-1 break-all text-xl font-semibold">{currency(preview.new_amount)}</p></div>
    <div className={panel}><p className="text-sm text-slate-600">Carried forward ({preview.carry_forward_count} invoices)</p>
      <p className="mt-1 break-all text-xl font-semibold">{currency(preview.carry_forward_amount)}</p></div>
    <div className="rounded-xl bg-[#163653] p-4 text-white"><p className="text-sm text-slate-200">Total outstanding</p>
      <p className="mt-1 break-all text-xl font-semibold">{currency(preview.total_amount)}</p></div>
  </div>;
}

function PreviewGroups({ preview, selected, toggle, busy }: {
  preview: BatchPreview; selected?: Set<string>; toggle?: (ids: string[], checked: boolean) => void; busy: boolean;
}) {
  return <div className="space-y-4">{preview.groups.map(group => {
    const ids = group.customers.flatMap(customer => customer.invoices.map(line => line.invoice_id));
    return <section key={group.salesman_id ?? "direct"} className={panel}>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div><h3 className={heading}>{group.salesman_name || "Direct company sales"}</h3>
          <p className="text-sm text-slate-600">{[group.salesman_code, group.region].filter(Boolean).join(" · ")}{group.region ? " · " : ""}{group.customer_count} customers · {group.invoice_count} invoices</p></div>
        <div className="flex items-center gap-3"><strong>{currency(group.total_amount)}</strong>
          {toggle && <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={ids.every(id => selected?.has(id))} disabled={busy}
            onChange={e => toggle(ids, e.target.checked)}/> Select group</label>}</div>
      </div>
      {group.customers.map(customer => {
        const customerIds = customer.invoices.map(line => line.invoice_id);
        return <div key={customer.customer_id} className="mt-4 overflow-hidden rounded-lg border border-slate-200">
          <div className="flex flex-wrap items-center justify-between gap-2 bg-slate-50 p-3">
            <div className="font-medium">{customer.customer_name} <span className="text-xs font-normal text-slate-500">{customer.customer_code}</span></div>
            <div className="flex items-center gap-3"><strong>{currency(customer.total_amount)}</strong>
              {toggle && <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={customerIds.every(id => selected?.has(id))} disabled={busy}
                onChange={e => toggle(customerIds, e.target.checked)}/> Select customer</label>}</div>
          </div>
          <div className="overflow-x-auto"><table className="w-full min-w-[920px] text-left text-sm">
            <thead className="bg-white text-xs text-slate-600"><tr>
              {toggle && <th className={cell}>Select</th>}
              <th className={cell}>Invoice / due</th><th className={cell}>Billing statement</th>
              <th className={numberCell}>Original</th><th className={numberCell}>Returns</th><th className={numberCell}>Paid</th><th className={numberCell}>Outstanding (฿)</th>
            </tr></thead>
            <tbody>{customer.invoices.map(line => <tr key={line.invoice_id} className="border-t border-slate-100">
              {toggle && <td className={cell}><input type="checkbox" className="h-4 w-4 accent-[#163653]" aria-label={"Select " + line.invoice_number}
                checked={selected?.has(line.invoice_id) ?? false} disabled={busy} onChange={e => toggle([line.invoice_id], e.target.checked)}/></td>}
              <td className={cell}><strong>{line.invoice_number}</strong><p className="text-xs text-slate-500">{dateLabel(line.invoice_date)} · Due {dateLabel(line.due_date)}</p></td>
              <td className={cell}><KindBadge kind={line.kind}/>{line.billing_statement_number && <p className="mt-1 text-xs">{line.billing_statement_number}</p>}</td>
              <td className={numberCell}>{money(line.original_amount)}</td><td className={numberCell}>{money(line.returned_amount)}</td>
              <td className={numberCell}>{money(line.paid_amount)}</td><td className={numberCell + " font-semibold"}>{money(line.outstanding_amount)}</td>
            </tr>)}</tbody>
          </table></div>
        </div>;
      })}
    </section>;
  })}</div>;
}

function BatchTable({ rows, open, openRun }: { rows: BatchSummary[]; open: (id: string) => void; openRun?: (id: string) => void }) {
  return <div className="overflow-x-auto"><table className="w-full min-w-[780px] text-left text-sm">
    <thead className="bg-slate-50 text-xs text-slate-600"><tr>
      <th className={cell}>Batch no.</th><th className={cell}>Salesman / region</th><th className={cell}>Billing date</th>
      <th className={numberCell}>Customers</th><th className={numberCell}>Invoices</th><th className={numberCell}>Total (฿)</th><th className={cell}>Actions</th>
    </tr></thead><tbody>
      {rows.map(row => <tr key={row.id} className="border-b border-slate-100">
        <td className={cell + " font-medium"}>{row.batch_number}</td>
        <td className={cell}>{owner(row)}<p className="text-xs text-slate-500">{row.salesman_snapshot?.region}</p></td>
        <td className={cell}>{dateLabel(row.billing_date)}</td><td className={numberCell}>{row.customer_count}</td>
        <td className={numberCell}>{row.invoice_count}</td><td className={numberCell + " font-semibold"}>{money(row.total_amount)}</td>
        <td className={cell}><div className="flex gap-1"><Button size="sm" variant="outline" onClick={() => open(row.id)}>View Batch</Button>
          {openRun && <Button size="sm" variant="ghost" onClick={() => openRun(row.run_id)}>View Run</Button>}</div></td>
      </tr>)}
      {!rows.length && <tr><td colSpan={7} className="p-8 text-center text-slate-500">No confirmed batches found.</td></tr>}
    </tbody>
  </table></div>;
}

function History({ open, openRun, state, setState }: {
  open: (id: string) => void;
  openRun: (id: string) => void;
  state: BatchHistoryState;
  setState: (state: BatchHistoryState) => void;
}) {
  const edit = (changes: Partial<BatchHistoryState>) => setState({ ...state, ...changes, page: 0 });
  const salesmen = useQuery({ queryKey: ["billing-batches", "salesmen"], queryFn: getBatchSalesmen, ...fresh });
  const filters = historyQuery(state, todayBangkok());
  const valid = validHistory(state);
  const query = useQuery({
    queryKey: ["billing-batches", "history", filters],
    queryFn: () => getBillingBatches(filters), enabled: valid, ...fresh,
  });
  const rows = query.data ?? [];
  return <section className={panel}>
    <div className="mb-4"><h2 className={heading}>Confirmed batches</h2>
      <p className="text-sm text-slate-600">Amounts saved at confirmation, not current balances.</p></div>
    <div className="mb-4 flex flex-wrap items-end gap-3">
      <label className="text-sm">Billing date<select className={field} value={state.preset}
        onChange={e => edit({ preset: e.target.value as HistoryPreset })}>
        <option value="month">This Month</option><option value="lastMonth">Last Month</option>
        <option value="year">This Year</option><option value="all">All Time</option>
        <option value="custom">Custom date range</option>
      </select></label>
      {state.preset === "custom" && <>
        <label className="text-sm">From<input type="date" className={field} value={state.from}
          onChange={e => edit({ from: e.target.value })}/></label>
        <label className="text-sm">To<input type="date" className={field} value={state.to}
          onChange={e => edit({ to: e.target.value })}/></label>
      </>}
      <label className="text-sm">Salesman<select className={field} value={state.owner} onChange={e => edit({ owner: e.target.value })}>
        <option value="">All owners</option><option value="direct">Direct company sales</option>
        {(salesmen.data ?? []).map(rep => <option key={rep.id} value={rep.id}>{rep.name}{rep.region ? " — " + rep.region : ""}{!rep.is_active ? " (inactive)" : ""}</option>)}
      </select></label>
      <label className="text-sm">Batch number<input type="search" className={field} maxLength={100} value={state.search}
        placeholder="Search batch number" onChange={e => edit({ search: e.target.value })}/></label>
      <Button variant="outline" disabled={!valid} onClick={() => { void query.refetch(); void salesmen.refetch(); }}>Refresh</Button>
    </div>
    {salesmen.isError && <ErrorMessage message={getApiErrorMessage(salesmen.error)}/>}
    {!valid ? <p role="alert" className="text-sm text-red-700">Select a valid start and end date.</p> :
      query.isPending ? <p className="p-4">Loading batches...</p> : query.isError ? <ErrorMessage message={getApiErrorMessage(query.error)}/> :
      <><BatchTable rows={rows.slice(0, PAGE)} open={open} openRun={openRun}/><Pagination page={state.page} more={rows.length > PAGE} disabled={query.isFetching} onChange={page => setState({...state, page})}/></>}
  </section>;
}

function Detail({ id, onStatement, openRun, back }: { id: string; onStatement: Props["onStatement"]; openRun: (id: string) => void; back: () => void }) {
  const query = useQuery({ queryKey: ["billing-batches", "detail", id], queryFn: () => getBillingBatch(id), ...fresh });
  const batch = query.data;
  return <div className="space-y-4">
    <Button variant="outline" onClick={back}>Back to batches</Button>
    {query.isPending ? <p>Loading batch...</p> : query.isError ? <ErrorMessage message={getApiErrorMessage(query.error)}/> : batch && <>
      <section className={panel}><div className="flex flex-wrap justify-between gap-3"><div><h2 className="text-lg font-semibold text-[#163653]">{batch.batch_number}</h2>
        <p>{owner(batch)} {batch.salesman_snapshot?.region && " · " + batch.salesman_snapshot.region}</p><p className="text-sm text-slate-600">Billing period: {dateLabel(batch.period_start)} – {dateLabel(batch.period_end)} · Billing date: {dateLabel(batch.billing_date)}</p></div>
        <div><p className="text-xs text-slate-500">Confirmed total</p><p className="text-2xl font-semibold">{currency(batch.total_amount)}</p><p className="text-sm text-slate-600">{batch.customer_count} customers · {batch.invoice_count} invoices</p></div></div>
        <Button variant="outline" className="mt-3" onClick={() => openRun(batch.run_id)}>View Run</Button></section>
      <CollectionPdfActions batchId={batch.id} batchNumber={batch.batch_number}/>
      <section className={panel}><h3 className={heading}>Included invoices</h3><p className="mb-3 text-sm text-slate-600">Amounts are historical. Statement status reflects the linked document now.</p>
        <div className="overflow-x-auto"><table className="w-full min-w-[960px] text-left text-sm"><thead className="bg-slate-50 text-xs text-slate-600"><tr>
          <th className={cell}>Customer</th><th className={cell}>Invoice</th><th className={cell}>Billing statement</th><th className={numberCell}>Original</th><th className={numberCell}>Returns</th><th className={numberCell}>Paid</th><th className={numberCell}>Outstanding (฿)</th>
        </tr></thead><tbody>{batch.items.map(line => <tr key={line.invoice_id} className="border-b border-slate-100">
          <td className={cell}>{line.customer_snapshot.name || line.customer_id}<p className="text-xs text-slate-500">{line.customer_snapshot.code}</p></td>
          <td className={cell}>{line.invoice_number}<p className="text-xs text-slate-500">{dateLabel(line.invoice_date)}</p></td>
          <td className={cell}><button className="text-blue-800 underline" onClick={() => onStatement(line.billing_statement_id)}>{line.billing_statement_number || "View statement"}</button>
            <p className="my-1 text-xs text-slate-600">{line.statement_status}</p><KindBadge kind={line.kind}/></td>
          <td className={numberCell}>{money(line.original_amount)}</td><td className={numberCell}>{money(line.returned_amount)}</td>
          <td className={numberCell}>{money(line.paid_amount)}</td><td className={numberCell + " font-semibold"}>{money(line.outstanding_amount)}</td>
        </tr>)}</tbody></table></div>
      </section>
    </>}
  </div>;
}

function RunView({ id, initial, open, back }: { id: string; initial: BillingRun | null; open: (id: string) => void; back: () => void }) {
  const query = useQuery({ queryKey: ["billing-batches", "run", id], queryFn: () => getBillingRun(id), initialData: initial?.id === id ? initial : undefined, ...fresh });
  const run = query.data;
  return <div className="space-y-4"><Button variant="outline" onClick={back}>Back to batches</Button>
    {query.isError && <ErrorMessage message={getApiErrorMessage(query.error)}/>}
    {query.isPending ? <p>Loading run...</p> : run && <section className={panel}>
      <div className="mb-4 flex flex-wrap justify-between gap-4"><div><h2 className={heading}>Confirmed billing run</h2>
        <p className="text-sm text-slate-600">{dateLabel(run.billing_date)} · {run.batches.length} owner batches</p></div>
        <div className="text-right"><p className="text-sm text-slate-600">Total outstanding at confirmation</p><strong className="text-2xl">{currency(run.total_amount)}</strong></div></div>
      <BatchTable rows={run.batches} open={open}/>
    </section>}
  </div>;
}

function loadState(): { pending: BatchConfirm | null; error: string } {
  try { return { pending: readPending(localStorage), error: "" }; }
  catch { return { pending: null, error: "Billing recovery storage is unavailable or invalid. Confirmations are blocked until it is restored. Check batch history; do not clear a saved request without verifying it." }; }
}

export default function BillingCentre({ onIndividual, onStatement }: Props) {
  const qc = useQueryClient();
  const [screen, setScreen] = useState<Screen>("history");
  const [history, setHistory] = useState(initialHistory);
  const [saved, setSaved] = useState(loadState);
  const [filters, setFilters] = useState(initialFilters);
  const [candidate, setCandidate] = useState<BatchPreview | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [review, setReview] = useState<BatchPreview | null>(null);
  const [due, setDue] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [detailId, setDetailId] = useState("");
  const [runId, setRunId] = useState("");
  const [lastRun, setLastRun] = useState<BillingRun | null>(null);
  const lock = useRef(false);
  const salesmen = useQuery({ queryKey: ["billing-batches", "salesmen"], queryFn: getBatchSalesmen, enabled: screen === "new", ...fresh });
  const open = (id: string) => { setDetailId(id); setScreen("detail"); };
  const openRun = (id: string) => { setRunId(id); setScreen("run"); };
  const back = () => { setError(""); setNotice(""); setScreen("history"); };
  function resetPreview() { setCandidate(null); setReview(null); setSelected(new Set()); }
  function edit(changes: Partial<BatchFilters>) {
    setFilters(prev => ({ ...prev, ...changes })); resetPreview(); setError("");
  }
  function start() { setFilters(initialFilters()); setDue(""); resetPreview(); setError(""); setNotice(""); setScreen("new"); }
  function toggle(ids: string[], checked: boolean) {
    setSelected(prev => { const next = new Set(prev); ids.forEach(id => { if (checked) next.add(id); else next.delete(id); }); return next; });
  }
  async function calculate(isSelection: boolean) {
    if (lock.current) return;
    if (!validFilters(filters, todayBangkok())) return;
    if (isSelection && (!candidate || !selected.size)) return;
    lock.current = true; setBusy(true); setError(""); setReview(null);
    if (!isSelection) resetPreview();
    try {
      const next = await previewBillingBatch(isSelection && candidate ? selectionFilters(candidate, selected) : filters);
      if (isSelection) setReview(next);
      else { setCandidate(next); setSelected(new Set(invoiceIds(next))); }
    } catch (err) { setError(getApiErrorMessage(err)); }
    finally { lock.current = false; setBusy(false); }
  }
  async function submit(payload: BatchConfirm) {
    if (lock.current) return;
    lock.current = true; setBusy(true); setError(""); setNotice("");
    try {
      persistPending(localStorage, payload);
      setSaved({ pending: payload, error: "" });
    } catch {
      setSaved(loadState());
      setError("The request could not be saved safely. No confirmation was sent. Reload and check recovery storage.");
      lock.current = false; setBusy(false); return;
    }
    let result: BillingRun;
    try {
      result = await confirmBillingBatch(payload);
    } catch (err) {
      const status = isAxiosError(err) ? err.response?.status : undefined;
      if (status === 409 || status === 422) {
        try { clearPending(localStorage, payload.request_id); setSaved(loadState()); }
        catch { setSaved({ pending: payload, error: "" }); }
        resetPreview();
        setError(getApiErrorMessage(err) + " Generate a fresh preview before confirming again.");
      } else setError(getApiErrorMessage(err) + " The outcome is uncertain. Retry the exact saved request.");
      lock.current = false; setBusy(false); return;
    }
    try { clearPending(localStorage, payload.request_id); setSaved(loadState()); }
    catch { setSaved({ pending: payload, error: "" }); }
    setLastRun(result); openRun(result.id); resetPreview();
    setNotice("Billing run confirmed. " + result.batches.length + " batch(es) saved.");
    lock.current = false; setBusy(false);
    // Invalidate all financial queries, including existing individual statement screens.
    void qc.invalidateQueries();
  }
  function confirmReview() {
    if (!review || lock.current) return;
    if (!window.confirm("Confirm this billing run for " + currency(review.total_amount) + "? New customer statements will be issued. Existing statements will be reused.")) return;
    try { void submit(confirmationPayload(review, due, newRequestId())); }
    catch (err) { setError(err instanceof Error ? err.message : "Cannot create confirmation request."); }
  }
  if (saved.pending) return <div className="space-y-4"><h1 className="text-xl font-semibold text-[#163653]">Billing Centre</h1>
    <section className={panel}><h2 className={heading}>{busy ? "Confirming billing run..." : "Billing confirmation awaiting recovery"}</h2>
      <p className="my-2 text-sm text-slate-600">The saved request will be retried with the same ID. Do not start another run until this one is resolved.</p>
      <p className="mb-3 text-xs text-slate-500 break-all">Request: {saved.pending.request_id}</p><ErrorMessage message={error}/>
      <Button className={primary + " mt-3"} disabled={busy} onClick={() => { if (saved.pending) void submit(saved.pending); }}>{busy ? "Confirming..." : "Retry saved confirmation"}</Button>
    </section></div>;
  return <div className="space-y-4 text-slate-900">
    <header className="flex flex-wrap items-start justify-between gap-3"><div><h1 className="text-2xl font-semibold text-[#163653]">Billing Centre</h1><p className="text-sm text-slate-600">ใบวางบิล · Bulk billing by salesman or direct company sales</p></div>
      <div className="flex flex-wrap gap-2"><Button variant="outline" disabled={busy} onClick={onIndividual}>Individual statements</Button>
        {screen !== "history" && <Button variant="outline" disabled={busy} onClick={back}>Batch history</Button>}
        <Button className={primary} disabled={busy || Boolean(saved.error)} onClick={start}>New batch</Button></div></header>
    <ErrorMessage message={saved.error || error}/>
    {notice && <p role="status" className="rounded-lg bg-emerald-50 p-3 text-sm text-emerald-900">{notice}</p>}
    {screen === "history" && <History open={open} openRun={openRun} state={history} setState={setHistory}/>}
    {screen === "detail" && <Detail id={detailId} onStatement={onStatement} openRun={openRun} back={back}/>}
    {screen === "run" && <RunView id={runId} initial={lastRun} open={open} back={back}/>}
    {screen === "new" && <>
      <section className={panel}><h2 className={heading}>Billing period and owner</h2>
        <fieldset disabled={busy} className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          <label className="text-sm">Scope<select className={field} value={filters.scope} onChange={e => edit({ scope: e.target.value as BatchScope, salesman_id: null })}>
            {scopes.map(scope => <option key={scope.value} value={scope.value}>{scope.label}</option>)}</select></label>
          {filters.scope === "salesman" && <label className="text-sm">Salesman<select className={field} value={filters.salesman_id ?? ""} onChange={e => edit({salesman_id: e.target.value || null})}>
            <option value="">Select salesman</option>{(salesmen.data ?? []).map(rep => <option key={rep.id} value={rep.id}>{rep.name}{rep.region ? " — " + rep.region : ""}{!rep.is_active ? " (inactive)" : ""}</option>)}</select></label>}
          <label className="text-sm">From<input type="date" className={field} value={filters.period_start} onChange={e => edit({period_start: e.target.value})}/></label>
          <label className="text-sm">To<input type="date" className={field} value={filters.period_end} onChange={e => edit({period_end: e.target.value})}/></label>
          <label className="text-sm">Billing date<input type="date" className={field} max={todayBangkok()} value={filters.billing_date} onChange={e => edit({billing_date: e.target.value})}/></label>
          <label className="text-sm">Due date override (optional)<input type="date" className={field} min={filters.billing_date} value={due} onChange={e => setDue(e.target.value)}/></label>
          <label className="flex items-center gap-2 text-sm sm:col-span-2"><input type="checkbox" checked={filters.include_older} onChange={e => edit({include_older:e.target.checked})}/> Include older unpaid invoices</label>
        </fieldset>
        {filters.scope === "salesman" && salesmen.isError && <div className="mt-3"><ErrorMessage message={getApiErrorMessage(salesmen.error)}/><Button variant="outline" onClick={() => void salesmen.refetch()}>Retry salesman list</Button></div>}
        <p className="mt-3 text-xs text-slate-600">Due date override only applies to new statements. Leave empty to use invoice due dates (not earlier than billing date).</p>
        <Button className={primary + " mt-4"} disabled={busy || !validFilters(filters, todayBangkok())} onClick={() => void calculate(false)}>{busy ? "Working..." : "Find outstanding invoices"}</Button>
      </section>
      {candidate && !review && <><PreviewTotals preview={candidate}/>
        <section className={panel}><div className="flex flex-wrap items-center justify-between gap-2"><div><h2 className={heading}>Select invoices</h2><p className="text-sm text-slate-600">{selected.size} of {candidate.invoice_count} selected · {currency(selectedSubtotal(candidate, selected))} selected. Review to verify current balances.</p></div>
          <div className="flex flex-wrap gap-2"><Button variant="outline" disabled={busy} onClick={() => setSelected(new Set(invoiceIds(candidate)))}>Select all</Button>
            <Button variant="outline" disabled={busy} onClick={() => setSelected(new Set())}>Deselect all</Button>
            <Button className={primary} disabled={busy || !selected.size} onClick={() => void calculate(true)}>Review selected invoices</Button></div></div>
          {!candidate.invoice_count && <p className="mt-3 text-sm text-slate-500">No outstanding invoices match these filters.</p>}</section>
        <PreviewGroups preview={candidate} selected={selected} toggle={toggle} busy={busy}/>
      </>}
      {review && <><PreviewTotals preview={review}/>
        <section className={panel}><div className="flex flex-wrap items-center justify-between gap-3"><div><h2 className={heading}>Review before issuing</h2>
          <p className="text-sm text-slate-600">Only the reviewed invoices will be included. No payments are recorded by confirming.</p></div>
          <div className="flex flex-wrap gap-2"><Button variant="outline" disabled={busy} onClick={() => setReview(null)}>Edit selection</Button>
            <Button className={primary} disabled={busy || !review.invoice_count || !validDueDate(due, review.filters.billing_date)} onClick={confirmReview}>Confirm billing batch</Button></div></div>
          {!validDueDate(due, review.filters.billing_date) && <p className="mt-2 text-sm text-red-700">Due date cannot precede the billing date.</p>}</section>
        <PreviewGroups preview={review} busy={busy}/>
      </>}
    </>}
  </div>;
}
