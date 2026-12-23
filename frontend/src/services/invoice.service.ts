import api from "./api";
import type { Invoice, InvoiceFilters, InvoiceFull } from "@/types/invoice";

export async function getInvoices(filters: InvoiceFilters = {}) {
  const response = await api.get<Invoice[]>("/invoices", { params: filters });
  return response.data;
}

export async function getInvoice(invoiceId: string) {
  const response = await api.get<InvoiceFull>(
    `/invoices/${encodeURIComponent(invoiceId)}`,
  );
  return response.data;
}
