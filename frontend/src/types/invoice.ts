import type { SalesLine, SalesTotals } from "@/types/sales";

export type InvoiceStatus = "issued" | "cancelled";

export interface CustomerSnapshot {
  code?: string | null;
  name?: string | null;
  contact_name?: string | null;
  phone?: string | null;
  email?: string | null;
  tax_id?: string | null;
  branch_code?: string | null;
  billing_address?: string | null;
  shipping_address?: string | null;
  province?: string | null;
  postal_code?: string | null;
}

export interface CompanySnapshot {
  name?: string | null;
  name_th?: string | null;
  address?: string | null;
  tax_id?: string | null;
  phone?: string | null;
  fax?: string | null;
}

export interface SalesmanSnapshot {
  code?: string | null;
  name?: string | null;
  nickname?: string | null;
  region?: string | null;
  commission_rate?: string | null;
}

export interface Invoice extends SalesTotals {
  id: string;
  invoice_number: string;
  sales_order_id: string;
  customer_id: string;
  salesman_id: string | null;
  customer_snapshot: CustomerSnapshot;
  company_snapshot: CompanySnapshot;
  salesman_snapshot: SalesmanSnapshot | null;
  commission_rate: string;
  invoice_date: string;
  due_date: string;
  credit_days: number;
  status: InvoiceStatus;
  notes: string | null;
  created_at: string;
  updated_at: string;
  issued_at: string;
  cancelled_at: string | null;
  cancellation_reason: string | null;
}

export interface InvoiceLine extends SalesLine {
  id: string;
  invoice_id: string;
  sales_order_item_id: string;
  allocated_discount: string;
  allocated_tax: string;
  line_total: string;
  created_at: string;
  updated_at: string;
}

export interface InvoiceFull extends Invoice {
  items: InvoiceLine[];
}

export interface InvoiceFilters {
  search?: string;
  status?: InvoiceStatus;
  date_from?: string;
  date_to?: string;
  customer_id?: string;
  skip?: number;
  limit?: number;
}
