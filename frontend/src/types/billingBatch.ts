export type BatchScope = "salesman" | "all_salesmen" | "direct" | "company";
export type BatchKind = "new" | "carry_forward";
export interface BatchFilters {
  scope: BatchScope;
  salesman_id?: string | null;
  period_start: string;
  period_end: string;
  billing_date: string;
  include_older: boolean;
  selected_invoice_ids?: string[] | null;
}
export interface BatchTotals {
  invoice_count: number;
  new_count: number;
  carry_forward_count: number;
  new_amount: string;
  carry_forward_amount: string;
  total_amount: string;
}
export interface BatchLine {
  invoice_id: string;
  invoice_number: string;
  invoice_date: string;
  due_date: string;
  original_amount: string;
  returned_amount: string;
  paid_amount: string;
  outstanding_amount: string;
  kind: BatchKind;
  billing_statement_id: string | null;
  billing_statement_number: string | null;
}
export interface BatchCustomer extends BatchTotals {
  customer_id: string;
  customer_name: string;
  customer_code: string | null;
  invoices: BatchLine[];
}
export interface BatchGroup extends BatchTotals {
  salesman_id: string | null;
  salesman_name: string | null;
  salesman_code: string | null;
  region: string | null;
  customer_count: number;
  customers: BatchCustomer[];
}
export interface BatchPreview extends BatchTotals {
  filters: BatchFilters;
  calculated_at: string;
  customer_count: number;
  groups: BatchGroup[];
  preview_token: string;
}
export interface BatchConfirm {
  filters: BatchFilters;
  preview_token: string;
  request_id: string;
  due_date?: string | null;
}
export interface SalesmanOption {
  id: string;
  code: string;
  name: string;
  region: string | null;
  is_active: boolean;
}
export interface BatchSummary {
  id: string;
  run_id: string;
  batch_number: string;
  salesman_id: string | null;
  salesman_snapshot: { name?: string; code?: string; region?: string } | null;
  billing_date: string;
  period_start: string;
  period_end: string;
  confirmed_at: string;
  total_amount: string;
  customer_count: number;
  invoice_count: number;
}
export interface BatchItemRead {
  invoice_id: string;
  invoice_number: string;
  invoice_date: string;
  customer_id: string;
  customer_snapshot: { name?: string; code?: string; billing_address?: string };
  billing_statement_id: string;
  billing_statement_number: string | null;
  statement_status: string;
  kind: BatchKind;
  original_amount: string;
  returned_amount: string;
  paid_amount: string;
  outstanding_amount: string;
}
export interface BatchDetail extends BatchSummary { items: BatchItemRead[] }
export interface BillingRun {
  id: string;
  request_id: string;
  scope: BatchScope;
  period_start: string;
  period_end: string;
  billing_date: string;
  confirmed_at: string;
  total_amount: string;
  batches: BatchSummary[];
}
export interface BatchListFilters {
  date_from?: string;
  date_to?: string;
  search?: string;
  salesman_id?: string;
  direct_only?: boolean;
  skip: number;
  limit: number;
}
