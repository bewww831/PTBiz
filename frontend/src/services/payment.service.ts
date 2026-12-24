import api from "./api";
import type {
  Receivable, ReceivableFilters, Payment, PaymentFilters, PaymentFull,
  PaymentRequest, PaymentPreview, PaymentCreate,
} from "@/types/payment";

export async function getReceivables(filters: ReceivableFilters = {}) {
  return (await api.get<Receivable[]>("/receivables", { params: filters })).data;
}
export async function getReceivable(invoiceId: string) {
  return (await api.get<Receivable>(`/receivables/${encodeURIComponent(invoiceId)}`)).data;
}
export async function getPayments(filters: PaymentFilters = {}) {
  return (await api.get<Payment[]>("/payments", { params: filters })).data;
}
export async function getPayment(id: string) {
  return (await api.get<PaymentFull>(`/payments/${encodeURIComponent(id)}`)).data;
}
export async function previewPayment(data: PaymentRequest) {
  return (await api.post<PaymentPreview>("/payments/preview", data)).data;
}
export async function createPayment(data: PaymentCreate) {
  return (await api.post<PaymentFull>("/payments", data)).data;
}
export async function cancelPayment(id: string, reason: string) {
  return (await api.post<PaymentFull>(`/payments/${encodeURIComponent(id)}/cancel`, { reason })).data;
}
