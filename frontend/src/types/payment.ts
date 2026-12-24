import type { CustomerSnapshot, CompanySnapshot } from "@/types/invoice";

export type PaymentMethod = "cash" | "bank_transfer" | "cheque" | "other";
export type PaymentStatus = "issued" | "cancelled";
export type ReceivableStatus = "unpaid" | "partially_paid" | "paid" | "fully_credited" | "no_balance" | "cancelled";

export interface Receivable {
  invoice_id: string;
  invoice_number: string;
  invoice_date: string;
  due_date: string;
  customer_id: string;
  customer_code: string | null;
  customer_name: string;
  invoice_status: "issued" | "cancelled";
  original_total_amount: string;
  total_returned_amount: string;
  adjusted_invoice_amount: string;
  total_paid_amount: string;
  outstanding_amount: string;
  payment_status: ReceivableStatus;
  is_overdue: boolean;
}
export interface ReceivableFilters {
  customer_id?: string;
  search?: string;
  date_from?: string;
  date_to?: string;
  outstanding_only?: boolean;
  overdue_only?: boolean;
  skip?: number;
  limit?: number;
}
export interface PaymentRequest {
  customer_id: string;
  payment_date: string;
  payment_method: PaymentMethod;
  reference: string | null;
  notes: string | null;
  total_amount: string;
  allocations: { invoice_id: string; amount: string }[];
}
export interface PaymentCreate extends PaymentRequest {
  request_id: string;
  preview_token: string;
}
export interface PaymentPreviewAllocation {
  invoice_id: string;
  invoice_number: string;
  invoice_date: string;
  due_date: string;
  original_total_amount: string;
  total_returned_amount: string;
  adjusted_invoice_amount: string;
  total_paid_amount: string;
  outstanding_before: string;
  amount: string;
  outstanding_after: string;
}
export interface PaymentPreview extends Omit<PaymentRequest, "allocations"> {
  customer_code: string | null;
  customer_name: string;
  allocations: PaymentPreviewAllocation[];
  preview_token: string;
}
export interface Payment extends Omit<PaymentRequest, "allocations"> {
  id: string;
  payment_number: string;
  request_id: string;
  customer_snapshot: CustomerSnapshot;
  company_snapshot: CompanySnapshot;
  status: PaymentStatus;
  issued_at: string;
  cancelled_at: string | null;
  cancellation_reason: string | null;
  created_at: string;
  updated_at: string;
}
export interface PaymentAllocation {
  id: string;
  payment_id: string;
  invoice_id: string;
  invoice_number: string;
  invoice_date: string;
  amount: string;
  created_at: string;
  updated_at: string;
}
export interface PaymentFull extends Payment {
  allocations: PaymentAllocation[];
}
export interface PaymentFilters {
  customer_id?: string;
  invoice_id?: string;
  search?: string;
  status?: PaymentStatus;
  date_from?: string;
  date_to?: string;
  skip?: number;
  limit?: number;
}
