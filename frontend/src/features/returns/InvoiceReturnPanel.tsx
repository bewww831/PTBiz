import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { RotateCcw, Wallet } from "lucide-react";
import { Button } from "@/components/ui/button";
import { getReturnAvailability } from "@/services/salesReturn.service";
import { getReceivable } from "@/services/payment.service";
import { getApiErrorMessage } from "@/utils/apiError";
import ReceivableBadge from "@/features/receivables/ReceivableBadge";
import { money } from "./returnUtils";

export default function InvoiceReturnPanel({ invoiceId }: { invoiceId: string }) {
  const navigate = useNavigate();
  const query = useQuery({
    queryKey: ["sales-returns", "availability", invoiceId],
    queryFn: () => getReturnAvailability(invoiceId),
  });
  const balance = useQuery({
    queryKey: ["receivables", "detail", invoiceId],
    queryFn: () => getReceivable(invoiceId),
  });
  const data = query.data;
  const r = balance.data;
  const canReturn = data?.invoice_status === "issued" && data.items.some(i => i.remaining_quantity > 0);
  const canPay = r?.invoice_status === "issued" && ["unpaid", "partially_paid"].includes(r.payment_status);
  return <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h3 className="font-semibold text-[#163653]">Returns and payments / ยอดคงค้าง</h3>
      {r && !balance.isError && <ReceivableBadge data={r}/>}
    </div>
    {balance.isError ? <div className="mt-3 text-sm text-red-700"><p role="alert">{getApiErrorMessage(balance.error)}</p><Button size="sm" variant="outline" onClick={() => void balance.refetch()}>Retry balance</Button></div>
      : !r ? <p className="mt-3 text-sm text-slate-500">Loading outstanding balance...</p>
      : <div className="mt-4 grid gap-3 text-sm sm:grid-cols-2 xl:grid-cols-5">
        {[
          ["Original total", r.original_total_amount],
          ["Return credits", r.total_returned_amount],
          ["Adjusted invoice", r.adjusted_invoice_amount],
          ["Amount paid", r.total_paid_amount],
          ["Outstanding", r.outstanding_amount],
        ].map(([label, amount], i) => <div key={label} className={i===4 ? "rounded-lg bg-blue-50 p-3 text-[#163653]" : "rounded-lg bg-slate-50 p-3"}><p className="text-xs text-slate-500">{label}</p><strong>฿{money(amount)}</strong></div>)}
      </div>}
    <div className="mt-4 flex flex-wrap gap-2">
      <Button variant="outline" onClick={() => navigate("/returns?invoiceFilter=" + encodeURIComponent(invoiceId))}>Return history</Button>
      <Button variant="outline" disabled={!canReturn || query.isFetching || query.isError} onClick={() => navigate("/returns?invoice=" + encodeURIComponent(invoiceId))}><RotateCcw className="h-4 w-4"/> Create return</Button>
      <Button variant="outline" onClick={() => navigate("/payments?invoiceFilter=" + encodeURIComponent(invoiceId))}>Payment history</Button>
      <Button className="bg-[#163653] text-white hover:bg-[#20496D]" disabled={!canPay || balance.isFetching || balance.isError} onClick={() => { if(r) navigate("/payments?customerId=" + encodeURIComponent(r.customer_id) + "&invoiceId=" + encodeURIComponent(invoiceId)); }}><Wallet className="h-4 w-4"/> Record payment</Button>
    </div>
    {query.isError ? <div className="mt-3 text-sm text-red-700"><p role="alert">{getApiErrorMessage(query.error)}</p><Button size="sm" variant="outline" onClick={() => void query.refetch()}>Retry return availability</Button></div>
      : !data ? <p className="mt-3 text-sm text-slate-500">Loading return availability...</p>
      : !canReturn && <p className="mt-3 text-sm text-slate-500">{data.invoice_status === "cancelled" ? "Cancelled invoices cannot be returned." : "No remaining quantities to return."}</p>}
  </section>;
}
