import api from "./api";
import type {
  InvoiceIssueResult,
  OrderInput,
  OrderPreview,
  OrderStatus,
  SalesOrder,
  SalesOrderFull,
} from "@/types/sales";

interface OrderFilters {
  search?: string;
  status?: OrderStatus;
  skip: number;
  limit: number;
}

export async function listSalesOrders(filters: OrderFilters) {
  return (await api.get<SalesOrder[]>("/sales-orders", { params: filters })).data;
}

export async function getSalesOrder(id: string) {
  return (await api.get<SalesOrderFull>(`/sales-orders/${id}`)).data;
}

export async function previewSalesOrder(data: OrderInput) {
  return (await api.post<OrderPreview>("/sales-orders/preview", data)).data;
}

export async function saveSalesOrder(data: OrderInput, id?: string) {
  const response = id
    ? await api.put<SalesOrderFull>(`/sales-orders/${id}`, data)
    : await api.post<SalesOrderFull>("/sales-orders", data);
  return response.data;
}

export async function deleteSalesOrder(id: string) {
  await api.delete(`/sales-orders/${id}`);
}

export async function issueSalesInvoice(id: string, invoiceDate: string, dueDate: string) {
  return (await api.post<InvoiceIssueResult>(`/invoices/from-order/${id}`, {
    invoice_date: invoiceDate,
    due_date: dueDate,
  })).data;
}
