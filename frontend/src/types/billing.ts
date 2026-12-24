import type { CompanySnapshot, CustomerSnapshot } from "@/types/invoice";
import type { PaymentCreate, PaymentMethod, PaymentStatus, Receivable } from "@/types/payment";

export type BillingStatus = "draft" | "issued" | "cancelled";
export type CollectionStatus = BillingStatus | "partially_paid" | "paid";
export interface BillingPeriod {
  customer_id: string;
  period_start: string;
  period_end: string;
  billing_date: string;
}
export interface BillingRequest extends BillingPeriod {
  due_date: string;
  invoice_ids: string[];
  notes: string | null;
  payment_instructions: string | null;
}
export interface BillingCreate extends BillingRequest {
  request_id: string;
  preview_token: string;
}
export interface BillingUpdate extends BillingRequest {
  expected_revision: number;
  preview_token: string;
}
export interface BillingIssue {
  expected_revision: number;
  preview_token: string;
}
export interface BillingCancel {
  expected_revision: number;
  reason: string;
}
export interface BillingInvoice {
  invoice_id: string;
  invoice_number: string;
  invoice_date: string;
  due_date: string;
  original_total_amount: string;
  total_returned_amount: string;
  total_paid_amount: string;
  outstanding_amount: string;
}
export interface BillingItemSnapshot extends BillingInvoice {
  line_number: number;
}
export interface BillingItem extends BillingItemSnapshot {
  id: string;
  billing_statement_id: string;
  current_balance: Receivable | null;
  created_at: string;
  updated_at: string;
}
export interface BillingPreview extends BillingRequest {
  customer_snapshot: CustomerSnapshot;
  company_snapshot: CompanySnapshot;
  total_amount: string;
  items: BillingItemSnapshot[];
  preview_token: string;
}
export interface BillingStatement extends Omit<BillingRequest, "invoice_ids"> {
  id: string;
  request_id: string;
  billing_statement_number: string | null;
  customer_snapshot: CustomerSnapshot;
  company_snapshot: CompanySnapshot;
  total_amount: string;
  status: BillingStatus;
  revision: number;
  issued_at: string | null;
  cancelled_at: string | null;
  cancellation_reason: string | null;
  created_at: string;
  updated_at: string;
  collection_status: CollectionStatus;
  current_outstanding_amount: string | null;
  is_overdue: boolean;
}
export interface BillingFull extends BillingStatement {
  items: BillingItem[];
}
export interface BillingFilters {
  customer_id?: string;
  search?: string;
  date_from?: string;
  date_to?: string;
  status?: CollectionStatus;
  overdue_only?: boolean;
  skip?: number;
  limit?: number;
}
export interface BillingPayment {
  payment_id: string;
  payment_number: string;
  payment_date: string;
  payment_method: PaymentMethod;
  reference: string | null;
  status: PaymentStatus;
  issued_at: string;
  cancelled_at: string | null;
  total_payment_amount: string;
  statement_allocated_amount: string;
  recorded_before_statement_issue: boolean | null;
  allocations: { invoice_id: string; invoice_number: string; amount: string }[];
}
export interface BillingCustomer {
  id: string;
  code: string;
  name: string;
  credit_days?: number;
  is_active?: boolean;
}
export type BillingOperation =
  | { kind: "create"; data: BillingCreate }
  | { kind: "update"; id: string; data: BillingUpdate }
  | { kind: "issue"; id: string; data: BillingIssue }
  | { kind: "cancel"; id: string; data: BillingCancel }
  | { kind: "payment"; id: string; data: PaymentCreate };
