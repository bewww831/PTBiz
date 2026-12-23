import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { RotateCcw } from "lucide-react";

import { Button } from "@/components/ui/button";
import { getReturnAvailability } from "@/services/salesReturn.service";
import { getApiErrorMessage } from "@/utils/apiError";
import { money } from "./returnUtils";

export default function InvoiceReturnPanel({ invoiceId }: { invoiceId: string }) {
  const navigate = useNavigate();
  const query = useQuery({
    queryKey: ["sales-returns", "availability", invoiceId],
    queryFn: () => getReturnAvailability(invoiceId),
  });
  const data = query.data;
  const canReturn = data?.invoice_status === "issued" && data.items.some(i => i.remaining_quantity > 0);
  return <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <h3 className="font-semibold text-[#163653]">Returns / รับคืนสินค้า</h3>
      <div className="flex flex-wrap gap-2">
        <Button variant="outline" onClick={() => navigate("/returns?invoiceFilter=" + encodeURIComponent(invoiceId))}>Return history</Button>
        <Button className="bg-[#163653] text-white hover:bg-[#20496D]" disabled={!canReturn || query.isFetching || query.isError} onClick={() => navigate("/returns?invoice=" + encodeURIComponent(invoiceId))}><RotateCcw className="h-4 w-4"/> Create Return</Button>
      </div>
    </div>
    {query.isError ? <div className="mt-3 text-sm text-red-700"><p role="alert">{getApiErrorMessage(query.error)}</p><Button size="sm" variant="outline" onClick={() => void query.refetch()}>Retry</Button></div>
      : !data ? <p className="mt-3 text-sm text-slate-500">Loading return balance...</p>
      : <div className="mt-4 grid gap-3 text-sm sm:grid-cols-3">
        <div className="rounded-lg bg-slate-50 p-3"><p className="text-xs text-slate-500">Original total</p><strong>฿{money(data.original_total_amount)}</strong></div>
        <div className="rounded-lg bg-slate-50 p-3"><p className="text-xs text-slate-500">Active return credits</p><strong>฿{money(data.total_returned_amount)}</strong></div>
        <div className="rounded-lg bg-slate-100 p-3"><p className="text-xs text-slate-500">Adjusted invoice value before payments</p><strong>฿{money(data.adjusted_invoice_amount)}</strong></div>
      </div>}
    {data && !canReturn && <p className="mt-3 text-sm text-slate-500">{data.invoice_status === "cancelled" ? "Cancelled invoices cannot be returned." : "No remaining quantities to return."}</p>}
  </section>;
}
