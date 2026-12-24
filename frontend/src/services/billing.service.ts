import api from "./api";
import type {
  BillingCancel, BillingCreate, BillingCustomer, BillingFilters,
  BillingFull, BillingIssue, BillingPayment, BillingPeriod, BillingPreview,
  BillingRequest, BillingStatement, BillingUpdate,
} from "@/types/billing";
import type { PaymentCreate, PaymentFull, PaymentPreview, PaymentRequest, Receivable } from "@/types/payment";

const BASE = "/billing-statements";
const path = (id: string) => BASE + "/" + encodeURIComponent(id);

export async function getBillingStatements(filters: BillingFilters = {}) {
  return (await api.get<BillingStatement[]>(BASE, { params: filters })).data;
}
export async function getBillingStatement(id: string) {
  return (await api.get<BillingFull>(path(id))).data;
}
export async function getBillingCustomers(search: string, skip: number, limit: number) {
  return (await api.get<BillingCustomer[]>("/customers", {
    params: { search: search || undefined, include_inactive: true, skip, limit },
  })).data;
}
export async function getEligibleInvoices(period: BillingPeriod, search: string, skip: number, limit: number) {
  return (await api.get<Receivable[]>(BASE + "/eligible-invoices", {
    params: { ...period, search: search || undefined, skip, limit },
  })).data;
}
export async function previewBilling(data: BillingRequest) {
  return (await api.post<BillingPreview>(BASE + "/preview", data)).data;
}
export async function createBilling(data: BillingCreate) {
  return (await api.post<BillingFull>(BASE, data)).data;
}
export async function updateBilling(id: string, data: BillingUpdate) {
  return (await api.put<BillingFull>(path(id), data)).data;
}
export async function previewSavedBilling(id: string) {
  return (await api.get<BillingPreview>(path(id) + "/preview")).data;
}
export async function issueBilling(id: string, data: BillingIssue) {
  return (await api.post<BillingFull>(path(id) + "/issue", data)).data;
}
export async function cancelBilling(id: string, data: BillingCancel) {
  return (await api.post<BillingFull>(path(id) + "/cancel", data)).data;
}
export async function getBillingPayments(id: string, skip: number, limit: number) {
  return (await api.get<BillingPayment[]>(path(id) + "/payments", { params: { skip, limit } })).data;
}
export async function previewBillingPayment(id: string, data: PaymentRequest) {
  return (await api.post<PaymentPreview>(path(id) + "/payments/preview", data)).data;
}
export async function createBillingPayment(id: string, data: PaymentCreate) {
  return (await api.post<PaymentFull>(path(id) + "/payments", data)).data;
}
