import type { Receivable } from "@/types/payment";
const labels = {
  unpaid: "Unpaid", partially_paid: "Partially paid", paid: "Paid",
  fully_credited: "Fully credited", no_balance: "No balance", cancelled: "Cancelled",
} as const;
export default function ReceivableBadge({ data }: { data: Receivable }) {
  const settled = ["paid", "fully_credited", "no_balance"].includes(data.payment_status);
  return <div className="flex flex-wrap gap-1">
    <span className={`rounded-full px-2.5 py-1 text-xs font-medium ${settled ? "bg-emerald-50 text-emerald-800" : data.payment_status === "cancelled" ? "bg-slate-100 text-slate-700" : "bg-amber-50 text-amber-900"}`}>{labels[data.payment_status]}</span>
    {data.is_overdue && <span className="rounded-full bg-red-50 px-2.5 py-1 text-xs font-medium text-red-800">Overdue</span>}
  </div>;
}
