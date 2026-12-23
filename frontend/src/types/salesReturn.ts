export type ReturnStatus = "issued" | "cancelled";

export interface ReturnTotals {
  subtotal: string;
  discount_amount: string;
  tax_amount: string;
  total_amount: string;
}

export interface ReturnItemSource {
  invoice_item_id: string;
  original_line_number: number;
  item_type: "product" | "service";
  item_code: string | null;
  item_name: string;
  unit_name: string;
  packaging_code: string | null;
  base_quantity: number;
  original_quantity: number;
  unit_price: string;
}

export interface ReturnAvailabilityItem extends ReturnItemSource {
  returned_quantity: number;
  remaining_quantity: number;
  original_line_subtotal: string;
  original_allocated_discount: string;
  original_allocated_tax: string;
  original_line_total: string;
}

export interface ReturnAvailability {
  invoice_id: string;
  invoice_number: string;
  invoice_date: string;
  customer_id: string;
  customer_name: string;
  invoice_status: "issued" | "cancelled";
  original_total_amount: string;
  total_returned_amount: string;
  adjusted_invoice_amount: string;
  items: ReturnAvailabilityItem[];
}

export interface ReturnRequest {
  invoice_id: string;
  return_date: string;
  reason: string;
  notes: string | null;
  items: { invoice_item_id: string; quantity: number }[];
}

export interface ReturnCreate extends ReturnRequest {
  request_id: string;
  preview_token: string;
}

export interface ReturnValuedItem extends ReturnItemSource {
  line_number: number;
  quantity: number;
  line_subtotal: string;
  allocated_discount: string;
  allocated_tax: string;
  line_total: string;
}

export interface ReturnPreview extends ReturnTotals {
  invoice_id: string;
  invoice_number: string;
  customer_id: string;
  customer_name: string;
  return_date: string;
  reason: string;
  notes: string | null;
  adjusted_invoice_amount_after: string;
  preview_token: string;
  items: (ReturnValuedItem & {
    returned_quantity_before: number;
    remaining_quantity_after: number;
  })[];
}

export interface SalesReturn extends ReturnTotals {
  id: string;
  return_number: string;
  request_id: string;
  invoice_id: string;
  invoice_number: string;
  customer_id: string;
  customer_code: string | null;
  customer_name: string;
  return_date: string;
  reason: string;
  notes: string | null;
  status: ReturnStatus;
  issued_at: string;
  cancelled_at: string | null;
  cancellation_reason: string | null;
  created_at: string;
  updated_at: string;
}

export interface SalesReturnFull extends SalesReturn {
  items: (ReturnValuedItem & {
    id: string;
    sales_return_id: string;
    created_at: string;
    updated_at: string;
  })[];
}

export interface ReturnFilters {
  search?: string;
  status?: ReturnStatus;
  invoice_id?: string;
  customer_id?: string;
  date_from?: string;
  date_to?: string;
  skip?: number;
  limit?: number;
}
