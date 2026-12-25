import { useRef, useState } from "react";
import { isAxiosError } from "axios";
import { Download, FileText, Loader2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import api from "@/services/api";
import { getApiErrorMessage } from "@/utils/apiError";

type CopyKind = "all" | "delivery" | "reserve" | "accounting";

async function pdfError(error: unknown): Promise<string> {
  if (isAxiosError(error) && error.response?.data instanceof Blob) {
    try {
      const data = JSON.parse(await error.response.data.text()) as {
        detail?: unknown;
      };
      if (typeof data.detail === "string") return data.detail;
    } catch {
      // Use the normal API error handler below.
    }
  }
  return getApiErrorMessage(error);
}

export default function InvoicePdfActions({
  invoiceId,
  invoiceNumber,
}: {
  invoiceId: string;
  invoiceNumber: string;
}) {
  const [copy, setCopy] = useState<CopyKind>("all");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const lock = useRef(false);

  async function makePdf(preview: boolean) {
    if (lock.current) return;
    setError("");
    // Open synchronously from the click, before waiting for the API.
    const popup = preview ? window.open("about:blank", "_blank") : null;
    if (preview && !popup) {
      setError("Allow pop-ups for PTBiz, or use Download PDF instead.");
      return;
    }
    if (popup) {
      popup.opener = null;
      if (popup.document.body) popup.document.body.textContent = "Generating invoice PDF...";
    }
    lock.current = true;
    setBusy(true);

    try {
      const response = await api.get<Blob>(
        `/invoices/${encodeURIComponent(invoiceId)}/pdf`,
        { params: { copy }, responseType: "blob", timeout: 90_000 },
      );
      if (!response.data.type.includes("application/pdf")) {
        throw new Error("The server did not return a PDF.");
      }
      const url = URL.createObjectURL(response.data);
      if (popup) {
        if (popup.closed) {
          URL.revokeObjectURL(url);
          return;
        }
        popup.location.replace(url);
        // Release the object URL after the preview tab is closed.
        const timer = window.setInterval(() => {
          if (popup.closed) {
            URL.revokeObjectURL(url);
            window.clearInterval(timer);
          }
        }, 2_000);
      } else {
        const link = document.createElement("a");
        link.href = url;
        link.download = `${invoiceNumber}-${copy}.pdf`;
        document.body.appendChild(link);
        link.click();
        link.remove();
        window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
      }
    } catch (requestError) {
      if (popup && !popup.closed) popup.close();
      setError(await pdfError(requestError));
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex flex-wrap items-end gap-3">
        <label className="min-w-[180px] flex-1 space-y-1 text-sm sm:flex-none">
          <span className="font-medium text-slate-700">Document copies</span>
          <select
            value={copy}
            disabled={busy}
            onChange={event => setCopy(event.target.value as CopyKind)}
            className="min-h-9 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
          >
            <option value="all">Saved copy set</option>
            <option value="delivery">Delivery copy</option>
            <option value="reserve">Reserve copy</option>
            <option value="accounting">Accounting copy</option>
          </select>
        </label>
        <Button
          disabled={busy}
          onClick={() => void makePdf(true)}
          className="bg-[#163653] text-white hover:bg-[#20496D]"
        >
          {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <FileText className="h-4 w-4" />}
          Preview / Print
        </Button>
        <Button disabled={busy} variant="outline" onClick={() => void makePdf(false)}>
          <Download className="h-4 w-4" /> Download PDF
        </Button>
      </div>
      {busy && <p role="status" className="mt-2 text-sm text-slate-500">Generating PDF…</p>}
      {error && <p role="alert" className="mt-2 text-sm text-red-700">{error}</p>}
    </section>
  );
}
