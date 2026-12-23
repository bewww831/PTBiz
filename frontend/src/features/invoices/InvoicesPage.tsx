import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Eye, FileText, RefreshCw, Search } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useDebounce } from "@/hooks/useDebounce";
import { getInvoice, getInvoices } from "@/services/invoice.service";
import { getApiErrorMessage } from "@/utils/apiError";
import type { InvoiceFull, InvoiceStatus } from "@/types/invoice";
import InvoicePdfActions from "./InvoicePdfActions";
import InvoiceReturnPanel from "@/features/returns/InvoiceReturnPanel";

const PAGE_SIZE = 25;
const panel = "rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5";
const input = "min-h-9 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900";
const heading = "text-lg font-semibold text-[#163653]";

// Display server-supplied decimal strings without floating-point conversion.
function money(value: string, minDecimals = 2): string {
  const [integer, fraction = ""] = value.split(".");
  const grouped = integer.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  const decimals = fraction.replace(/0+$/, "").padEnd(minDecimals, "0");
  return decimals ? `${grouped}.${decimals}` : grouped;
}

function dateLabel(value: string | null | undefined) {
  if (!value) return "—";
  const parts = value.slice(0, 10).split("-");
  return parts.length === 3 ? `${parts[2]}/${parts[1]}/${parts[0]}` : value;
}

function Status({ status }: { status: InvoiceStatus }) {
  return (
    <span className={status === "issued"
      ? "inline-flex rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-800"
      : "inline-flex rounded-full bg-red-50 px-2.5 py-1 text-xs font-medium text-red-800"}>
      {status === "issued" ? "Issued" : "Cancelled"}
    </span>
  );
}

function Field({ label, value }: { label: string; value: string | number | null | undefined }) {
  if (value === null || value === undefined || value === "") return null;
  return (
    <div className="min-w-0">
      <dt className="text-xs font-medium text-slate-500">{label}</dt>
      <dd className="mt-1 whitespace-pre-wrap break-words text-sm text-slate-900">{value}</dd>
    </div>
  );
}

function InvoiceDetails({ invoice }: { invoice: InvoiceFull }) {
  const customer = invoice.customer_snapshot;
  const company = invoice.company_snapshot;
  const salesman = invoice.salesman_snapshot;
  return (
    <div className="space-y-4">
      <section className={panel}>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-2xl font-semibold text-[#163653]">{invoice.invoice_number}</h2>
              <Status status={invoice.status} />
            </div>
            <p className="mt-1 text-sm text-slate-500">Sales document / ใบส่งของ</p>
          </div>
          <div className="text-right">
            <p className="text-sm text-slate-500">Original invoice total</p>
            <p className="text-2xl font-bold tabular-nums text-[#163653]">฿{money(invoice.total_amount)}</p>
          </div>
        </div>
        <dl className="mt-5 grid gap-4 border-t border-slate-200 pt-4 sm:grid-cols-3">
          <Field label="Invoice date" value={dateLabel(invoice.invoice_date)} />
          <Field label="Due date" value={dateLabel(invoice.due_date)} />
          <Field label="Credit days" value={invoice.credit_days} />
        </dl>
        {invoice.status === "cancelled" && (
          <div className="mt-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">
            <p className="font-medium">This invoice has been cancelled.</p>
            {invoice.cancelled_at && <p>Cancelled on {new Date(invoice.cancelled_at).toLocaleDateString("en-GB", { timeZone: "Asia/Bangkok" })}</p>}
            {invoice.cancellation_reason && <p className="whitespace-pre-wrap">{invoice.cancellation_reason}</p>}
          </div>
        )}
      </section>

      <div className="grid gap-4 lg:grid-cols-2">
        <section className={panel}>
          <h3 className={heading}>Customer / ลูกค้า</h3>
          <dl className="mt-4 grid gap-3 sm:grid-cols-2">
            <Field label="Customer code" value={customer.code} />
            <Field label="Customer name" value={customer.name} />
            <Field label="Contact" value={customer.contact_name} />
            <Field label="Phone" value={customer.phone} />
            <Field label="Tax ID" value={customer.tax_id} />
            <Field label="Branch" value={customer.branch_code} />
            <Field label="Billing address" value={customer.billing_address} />
            <Field label="Shipping address" value={customer.shipping_address} />
            <Field label="Province" value={customer.province} />
            <Field label="Postal code" value={customer.postal_code} />
          </dl>
        </section>
        <section className={panel}>
          <h3 className={heading}>Company and salesman</h3>
          <dl className="mt-4 grid gap-3 sm:grid-cols-2">
            <Field label="Company" value={company.name_th || company.name} />
            <Field label="Tax ID" value={company.tax_id} />
            <Field label="Address" value={company.address} />
            <Field label="Phone" value={company.phone} />
            <Field label="Salesman" value={salesman?.name || "Direct company sale"} />
            <Field label="Salesman code" value={salesman?.code} />
            <Field label="Sales region" value={salesman?.region} />
          </dl>
        </section>
      </div>

      <section className={panel}>
        <h3 className={heading}>Items / รายการสินค้า</h3>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full min-w-[850px] text-left text-sm">
            <thead className="border-b bg-slate-50 text-xs font-medium text-slate-600">
              <tr>
                <th className="p-3">No.</th>
                <th className="p-3">Code / Description</th>
                <th className="p-3">Unit</th>
                <th className="p-3 text-right">Quantity</th>
                <th className="p-3 text-right">Unit price</th>
                <th className="p-3 text-right">Subtotal</th>
                <th className="p-3 text-right">Discount</th>
                <th className="p-3 text-right">VAT</th>
                <th className="p-3 text-right">Total</th>
              </tr>
            </thead>
            <tbody>
              {invoice.items.map(line => (
                <tr key={line.id} className="border-b border-slate-100 align-top">
                  <td className="p-3">{line.line_number}</td>
                  <td className="p-3">
                    <div className="font-medium text-slate-900">{line.item_name}</div>
                    <div className="text-xs text-slate-500">{line.item_code || "Manual service"}</div>
                  </td>
                  <td className="p-3">
                    <div>{line.unit_name}</div>
                    {line.packaging_code && <div className="text-xs text-slate-500">{line.packaging_code}</div>}
                  </td>
                  <td className="p-3 text-right tabular-nums">{line.quantity.toLocaleString("en-US")}</td>
                  <td className="p-3 text-right tabular-nums">{money(line.unit_price)}</td>
                  <td className="p-3 text-right tabular-nums">{money(line.line_subtotal)}</td>
                  <td className="p-3 text-right tabular-nums">{money(line.allocated_discount)}</td>
                  <td className="p-3 text-right tabular-nums">{money(line.allocated_tax)}</td>
                  <td className="p-3 text-right font-medium tabular-nums">{money(line.line_total)}</td>
                </tr>
              ))}
              {invoice.items.length === 0 && <tr><td colSpan={9} className="p-6 text-center text-slate-500">No invoice lines found.</td></tr>}
            </tbody>
          </table>
        </div>
        <p className="mt-3 text-xs text-slate-500">Amounts in THB. Prices, discounts and taxes are the saved values at issuance.</p>
      </section>

      <div className="grid gap-4 lg:grid-cols-2">
        <section className={panel}>
          <h3 className={heading}>Notes</h3>
          <p className="mt-3 whitespace-pre-wrap break-words text-sm text-slate-600">{invoice.notes || "No notes"}</p>
        </section>
        <section className={panel}>
          <h3 className={heading}>Invoice total</h3>
          <dl className="mt-4 space-y-3 text-sm">
            <div className="flex justify-between gap-4"><dt>Subtotal</dt><dd className="tabular-nums">฿{money(invoice.subtotal)}</dd></div>
            <div className="flex justify-between gap-4"><dt>Overall discount{invoice.discount_type === "percentage" ? ` (${money(invoice.discount_value, 0)}%)` : ""}</dt><dd className="tabular-nums">−฿{money(invoice.discount_amount)}</dd></div>
            <div className="flex justify-between gap-4"><dt>VAT {invoice.vat_enabled ? `(${money(invoice.vat_rate, 0)}%)` : "(not applied)"}</dt><dd className="tabular-nums">฿{money(invoice.tax_amount)}</dd></div>
            <div className="flex justify-between gap-4 rounded-lg bg-slate-100 p-3 text-lg font-semibold text-[#163653]"><dt>Grand total</dt><dd className="tabular-nums">฿{money(invoice.total_amount)}</dd></div>
          </dl>
        </section>
      </div>
    </div>
  );
}

export default function InvoicesPage() {
  const [search, setSearch] = useState("");
  const term = useDebounce(search, 300);
  const [status, setStatus] = useState<InvoiceStatus | "">("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [page, setPage] = useState(0);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const dateValid = !from || !to || from <= to;

  const list = useQuery({
    queryKey: ["invoices", "list", term, status, from, to, page],
    queryFn: () => getInvoices({
      search: term || undefined,
      status: status || undefined,
      date_from: from || undefined,
      date_to: to || undefined,
      skip: page * PAGE_SIZE,
      limit: PAGE_SIZE + 1,
    }),
    enabled: dateValid && search === term,
  });
  const detail = useQuery({
    queryKey: ["invoices", "detail", selectedId],
    queryFn: () => getInvoice(selectedId!),
    enabled: selectedId !== null,
  });
  const rows = list.data?.slice(0, PAGE_SIZE) ?? [];

  function clearFilters() {
    setSearch("");
    setStatus("");
    setFrom("");
    setTo("");
    setPage(0);
  }

  if (selectedId) {
    return (
      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Button variant="outline" onClick={() => setSelectedId(null)}>
            <ArrowLeft className="h-4 w-4" /> Invoices
          </Button>
          <Button variant="outline" disabled={detail.isFetching} onClick={() => void detail.refetch()}>
            <RefreshCw className="h-4 w-4" /> Refresh
          </Button>
        </div>
        {detail.isError ? (
          <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800">
            {getApiErrorMessage(detail.error)}
          </div>
        ) : detail.data ? (
          <>
            <InvoicePdfActions key={detail.data.id} invoiceId={detail.data.id} invoiceNumber={detail.data.invoice_number} />
            <InvoiceReturnPanel invoiceId={detail.data.id} />
            <InvoiceDetails invoice={detail.data} />
          </>
        ) : <p className={panel}>Loading invoice...</p>}
      </div>
    );
  }

  return (
    <div className="space-y-5 text-slate-900">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold text-[#163653]">Invoices</h1>
          <p className="text-sm text-slate-600">View and search issued sales documents.</p>
        </div>
        <Button variant="outline" disabled={!dateValid || search !== term || list.isFetching} onClick={() => void list.refetch()}>
          <RefreshCw className="h-4 w-4" /> Refresh
        </Button>
      </header>
      <section className={panel}>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <label className="space-y-1 text-sm">
            <span className="font-medium">Search</span>
            <div className="flex items-center gap-2">
              <Search className="h-4 w-4 shrink-0 text-slate-500"/>
              <Input maxLength={255} value={search} placeholder="Invoice no. or customer" onChange={e => { setSearch(e.target.value); setPage(0); }} />
            </div>
          </label>
          <label className="space-y-1 text-sm">
            <span className="font-medium">Status</span>
            <select className={input} value={status} onChange={e => { setStatus(e.target.value as InvoiceStatus | ""); setPage(0); }}>
              <option value="">All statuses</option><option value="issued">Issued</option><option value="cancelled">Cancelled</option>
            </select>
          </label>
          <label className="space-y-1 text-sm">
            <span className="font-medium">From date</span>
            <Input type="date" value={from} onChange={e => { setFrom(e.target.value); setPage(0); }} />
          </label>
          <label className="space-y-1 text-sm">
            <span className="font-medium">To date</span>
            <Input type="date" value={to} onChange={e => { setTo(e.target.value); setPage(0); }} />
          </label>
        </div>
        <div className="mt-3 flex justify-end">
          <Button variant="outline" size="sm" onClick={clearFilters}>Clear filters</Button>
        </div>
        {!dateValid ? <p role="alert" className="mt-4 text-sm text-red-700">From date cannot be after to date.</p>
          : search !== term || list.isPending ? <p className="py-10 text-center text-sm text-slate-500">Loading invoices...</p>
          : list.isError ? <p role="alert" className="mt-4 text-sm text-red-700">{getApiErrorMessage(list.error)}</p>
          : <div className="mt-4 overflow-x-auto">
            <table className="w-full min-w-[760px] text-left text-sm">
              <thead className="border-b bg-slate-50 text-xs font-medium text-slate-600">
                <tr><th className="p-3">Invoice no.</th><th className="p-3">Customer</th><th className="p-3">Invoice date</th><th className="p-3">Due date</th><th className="p-3 text-right">Original total (฿)</th><th className="p-3">Status</th><th className="p-3">Action</th></tr>
              </thead>
              <tbody>
                {rows.map(invoice => (
                  <tr key={invoice.id} className="border-b border-slate-100 hover:bg-slate-50">
                    <td className="p-3 font-medium text-[#163653]">{invoice.invoice_number}</td>
                    <td className="p-3">
                      <p>{invoice.customer_snapshot.name || "—"}</p>
                      <p className="text-xs text-slate-500">{invoice.customer_snapshot.code}</p>
                    </td>
                    <td className="p-3">{dateLabel(invoice.invoice_date)}</td>
                    <td className="p-3">{dateLabel(invoice.due_date)}</td>
                    <td className="p-3 text-right font-medium tabular-nums">{money(invoice.total_amount)}</td>
                    <td className="p-3"><Status status={invoice.status} /></td>
                    <td className="p-3"><Button size="sm" variant="outline" onClick={() => setSelectedId(invoice.id)}><Eye className="h-4 w-4" /> View</Button></td>
                  </tr>
                ))}
                {rows.length === 0 && <tr><td colSpan={7} className="p-10 text-center text-slate-500"><FileText className="mx-auto mb-2 h-8 w-8" />No invoices found.</td></tr>}
              </tbody>
            </table>
          </div>}
        {dateValid && search === term && list.isSuccess && (
          <div className="mt-4 flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm text-slate-500">Page {page + 1}</p>
            <div className="flex gap-2">
              <Button variant="outline" disabled={page === 0 || list.isFetching} onClick={() => setPage(p => p - 1)}>Previous</Button>
              <Button variant="outline" disabled={(list.data?.length ?? 0) <= PAGE_SIZE || list.isFetching} onClick={() => setPage(p => p + 1)}>Next</Button>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
