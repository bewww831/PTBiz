import api from "./api";
import type {
  ReturnAvailability, ReturnCreate, ReturnFilters, ReturnPreview,
  ReturnRequest, SalesReturn, SalesReturnFull,
} from "@/types/salesReturn";

const BASE = "/sales-returns";

export async function getReturnAvailability(invoiceId: string) {
  return (await api.get<ReturnAvailability>(
    `${BASE}/availability/${encodeURIComponent(invoiceId)}`,
  )).data;
}

export async function getSalesReturns(filters: ReturnFilters = {}) {
  return (await api.get<SalesReturn[]>(BASE, { params: filters })).data;
}

export async function getSalesReturn(id: string) {
  return (await api.get<SalesReturnFull>(`${BASE}/${encodeURIComponent(id)}`)).data;
}

export async function previewSalesReturn(data: ReturnRequest) {
  return (await api.post<ReturnPreview>(`${BASE}/preview`, data)).data;
}

export async function createSalesReturn(data: ReturnCreate) {
  return (await api.post<SalesReturnFull>(BASE, data)).data;
}

export async function cancelSalesReturn(id: string, reason: string) {
  return (await api.post<SalesReturnFull>(
    `${BASE}/${encodeURIComponent(id)}/cancel`, { reason },
  )).data;
}
