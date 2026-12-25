export interface CommissionTotals {
  invoice_count: number;
  original_sales_ex_vat: string;
  returned_sales_ex_vat: string;
  net_sales_ex_vat: string;
  commission_amount: string;
}

export interface SalesmanCommissionSummary extends CommissionTotals {
  salesman_id: string;
  salesman_code: string | null;
  salesman_name: string;
  salesman_region: string | null;
}

export interface CommissionLine {
  event_key: string;
  event_type: string;
  batch_number: string | null;
  billing_statement_id: string | null;
  billing_statement_number: string | null;
  billing_date: string;
  invoice_id: string;
  invoice_number: string;
  invoice_date: string;
  customer_id: string | null;
  customer_code: string | null;
  customer_name: string;
  salesman_id: string;
  salesman_code: string | null;
  salesman_name: string;
  salesman_region: string | null;
  commission_rate: string;
  original_sales_ex_vat: string;
  returned_sales_ex_vat: string;
  net_sales_ex_vat: string;
  commission_amount: string;
}

export interface CommissionReport {
  date_from: string;
  date_to: string;
  salesman_id: string | null;
  calculated_at: string;
  basis: "permanent_invoice_ledger_ex_vat";
  pending_legacy_count: number;
  totals: CommissionTotals;
  salesmen: SalesmanCommissionSummary[];
  lines: CommissionLine[];
  skip: number;
  limit: number;
  has_more: boolean;
}

export interface CommissionFilters {
  date_from: string;
  date_to: string;
  salesman_id?: string;
  skip?: number;
  limit?: number;
}
