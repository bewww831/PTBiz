export type DiscountType = "none" | "amount" | "percentage";
export type OrderStatus = "draft" | "issued";

export interface OrderLineInput {
  catalog_item_id?: string;
  catalog_item_unit_id?: string;
  item_name?: string;
  unit_name?: string;
  quantity: number;
  unit_price: string;
}

export interface OrderInput {
  customer_id: string;
  salesman_id: string | null;
  order_date: string;
  due_date: string | null;
  credit_days: number | null;
  discount_type: DiscountType;
  discount_value: string;
  vat_enabled: boolean;
  vat_rate: string;
  notes: string | null;
  items: OrderLineInput[];
}

export interface SalesTotals {
  subtotal: string;
  discount_type: DiscountType;
  discount_value: string;
  discount_amount: string;
  vat_enabled: boolean;
  vat_rate: string;
  tax_amount: string;
  total_amount: string;
}

export interface SalesLine {
  line_number: number;
  catalog_item_id: string | null;
  catalog_item_unit_id: string | null;
  item_type: "product" | "service";
  item_code: string | null;
  item_name: string;
  unit_name: string;
  packaging_code: string | null;
  base_quantity: number;
  quantity: number;
  unit_price: string;
  line_subtotal: string;
}

export interface SalesOrder extends SalesTotals {
  id: string;
  order_number: string;
  customer_id: string;
  salesman_id: string | null;
  order_date: string;
  due_date: string | null;
  credit_days: number;
  status: OrderStatus;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export interface SalesOrderFull extends SalesOrder {
  items: (SalesLine & { id: string })[];
}

export interface OrderPreview extends SalesTotals {
  customer_id: string;
  salesman_id: string | null;
  order_date: string;
  due_date: string;
  credit_days: number;
  notes: string | null;
  items: (SalesLine & {
    allocated_discount: string;
    allocated_tax: string;
    line_total: string;
  })[];
}

export interface InvoiceIssueResult {
  id: string;
  invoice_number: string;
  sales_order_id: string;
  invoice_date: string;
  total_amount: string;
  status: "issued" | "cancelled";
}
