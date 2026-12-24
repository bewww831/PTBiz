import { Button } from "@/components/ui/button";
import { dateLabel, money } from "@/features/returns/returnUtils";
import type { BillingInvoice, BillingStatement } from "@/types/billing";

const labels = { draft: "Draft", issued: "Issued", partially_paid: "Partially paid", paid: "Paid / settled", cancelled: "Cancelled" } as const;
export function BillingBadge({ record }: { record: BillingStatement }) {
  return <div className="flex flex-wrap gap-1">
    <span className={`rounded-full px-2.5 py-1 text-xs font-medium ${record.collection_status === "paid" ? "bg-emerald-50 text-emerald-800" : record.collection_status === "cancelled" ? "bg-red-50 text-red-800" : record.collection_status === "draft" ? "bg-slate-100 text-slate-700" : "bg-blue-50 text-blue-800"}`}>{labels[record.collection_status]}</span>
    {record.is_overdue && <span className="rounded-full bg-red-50 px-2.5 py-1 text-xs font-medium text-red-800">Overdue</span>}
  </div>;
}
export function ErrorMessage({ message }: { message: string }) {
  return message ? <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">{message}</p> : null;
}
export function Pagination({ page, more, disabled = false, onChange }: { page: number; more: boolean; disabled?: boolean; onChange: (page: number) => void }) {
  return <div className="mt-3 flex items-center justify-between gap-2"><span className="text-sm text-slate-500">Page {page + 1}</span><div className="flex gap-2"><Button size="sm" variant="outline" disabled={page === 0 || disabled} onClick={() => onChange(page - 1)}>Previous</Button><Button size="sm" variant="outline" disabled={!more || disabled} onClick={() => onChange(page + 1)}>Next</Button></div></div>;
}
export function InvoiceTable({ rows, selected, onToggle, busy = false }: {
  rows: BillingInvoice[]; selected?: Record<string, BillingInvoice>; onToggle?: (row: BillingInvoice, checked: boolean) => void; busy?: boolean;
}) {
  return <div className="overflow-x-auto"><table className="w-full min-w-[800px] text-left text-sm"><thead className="bg-slate-50 text-xs text-slate-600"><tr>
    {onToggle && <th className="p-2">Select</th>}
    {["Invoice", "Invoice date", "Due date", "Original", "Returns", "Paid", "Outstanding (฿)"].map((label, i) => <th key={label} className={i >= 3 ? "p-2 text-right" : "p-2"}>{label}</th>)}
  </tr></thead><tbody>{rows.map(row => <tr key={row.invoice_id} className="border-b border-slate-100">
    {onToggle && <td className="p-2"><input type="checkbox" className="h-4 w-4 accent-[#163653]" aria-label={`Select ${row.invoice_number}`} checked={Boolean(selected?.[row.invoice_id])} disabled={busy} onChange={e => onToggle(row, e.target.checked)}/></td>}
    <td className="p-2 font-medium text-[#163653]">{row.invoice_number}</td><td className="p-2">{dateLabel(row.invoice_date)}</td><td className="p-2">{dateLabel(row.due_date)}</td>
    {[row.original_total_amount, row.total_returned_amount, row.total_paid_amount, row.outstanding_amount].map((amount, i) => <td key={i} className={i === 3 ? "p-2 text-right font-semibold" : "p-2 text-right"}>{money(amount)}</td>)}
  </tr>)}{rows.length === 0 && <tr><td colSpan={onToggle ? 8 : 7} className="p-6 text-center text-slate-500">No invoices.</td></tr>}</tbody></table></div>;
}
