import { useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Search, Trash2, ArrowLeft, FileText, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useCatalogItem, useCatalogItems } from "@/hooks/useCatalog";
import { useDebounce } from "@/hooks/useDebounce";
import { useUnits } from "@/hooks/useUnits";
import api from "@/services/api";
import {
  deleteSalesOrder, getSalesOrder, issueSalesInvoice,
  listSalesOrders, previewSalesOrder, saveSalesOrder,
} from "@/services/sales.service";
import { getApiErrorMessage } from "@/utils/apiError";
import type { DiscountType, OrderInput, OrderStatus, SalesOrderFull } from "@/types/sales";

const field = "min-h-9 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900";
const primary = "bg-[#163653] text-white hover:bg-[#20496D]";
const panel = "rounded-xl border border-slate-200 bg-white p-4 text-slate-900 sm:p-5";
const maxQuantity = 2147483647;

interface CustomerRecord {
  id: string; code: string; name: string; credit_days: number; is_active: boolean;
}
interface SalesmanRecord {
  id: string; code: string; name: string; region: string | null; is_active: boolean;
}
interface Row {
  key: string;
  itemId: string | null;
  unitId: string | null;
  name: string;
  code: string | null;
  unit: string;
  packagingCode: string | null;
  base: number;
  quantity: string;
  price: string;
}

function today() {
  return new Date(Date.now() + 7 * 60 * 60 * 1000).toISOString().slice(0, 10);
}
function money(value: string) {
  const [whole, fraction = ""] = value.split(".");
  return whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",") + "." + fraction.padEnd(2, "0");
}
function trimDecimal(value: string) {
  return value.includes(".") ? value.replace(/0+$/, "").replace(/\.$/, "") : value;
}
function validQuantity(value: string) {
  return /^\d+$/.test(value) && Number(value) > 0 && Number(value) <= maxQuantity;
}
function validPrice(value: string) {
  return /^\d{1,14}(\.\d{1,4})?$/.test(value);
}
function validRate(value: string) {
  return /^\d{1,3}(\.\d{1,4})?$/.test(value) && Number(value) <= 100;
}
function errorText(error: unknown) {
  return getApiErrorMessage(error);
}

function CustomerLabel({ id }: { id: string }) {
  const query = useQuery({
    queryKey: ["customer-by-id", id],
    queryFn: async () => (await api.get<CustomerRecord>(`/customers/${id}`)).data,
    staleTime: 30000,
  });
  return query.data ? <>{query.data.name}<span className="block text-xs text-slate-500">{query.data.code}</span></>
    : <span className="text-xs text-slate-500">{query.isError ? "Customer unavailable" : "Loading..."}</span>;
}

function Editor({ existing, onBack, onFinish }: {
  existing?: SalesOrderFull;
  onBack: () => void;
  onFinish: (message: string) => void;
}) {
  const qc = useQueryClient();
  const lock = useRef(false);
  const [savedId, setSavedId] = useState(existing?.id);
  const [savedNumber, setSavedNumber] = useState(existing?.order_number);
  const [customerId, setCustomerId] = useState(existing?.customer_id ?? "");
  const [salesmanId, setSalesmanId] = useState(existing?.salesman_id ?? "");
  const [customerSearch, setCustomerSearch] = useState("");
  const [salesmanSearch, setSalesmanSearch] = useState("");
  const [orderDate, setOrderDate] = useState(existing?.order_date ?? today());
  const [dueDate, setDueDate] = useState(existing?.due_date ?? "");
  const [creditDays, setCreditDays] = useState(existing ? String(existing.credit_days) : "");
  const [discountType, setDiscountType] = useState<DiscountType>(existing?.discount_type ?? "none");
  const [discount, setDiscount] = useState(trimDecimal(existing?.discount_value ?? "0"));
  const [vat, setVat] = useState(existing?.vat_enabled ?? false);
  const [vatRate, setVatRate] = useState(existing?.vat_enabled ? trimDecimal(existing.vat_rate) : "7");
  const [notes, setNotes] = useState(existing?.notes ?? "");
  const [rows, setRows] = useState<Row[]>(() => existing?.items.map(item => ({
    key: item.id, itemId: item.catalog_item_id, unitId: item.catalog_item_unit_id,
    name: item.item_name, code: item.item_code, unit: item.unit_name,
    packagingCode: item.packaging_code, base: item.base_quantity,
    quantity: String(item.quantity), price: item.unit_price,
  })) ?? []);
  const [mode, setMode] = useState<"catalogue" | "manual">("catalogue");
  const [productSearch, setProductSearch] = useState("");
  const [itemId, setItemId] = useState("");
  const [packageId, setPackageId] = useState("");
  const [quantity, setQuantity] = useState("1");
  const [priceOverride, setPriceOverride] = useState<string | null>(null);
  const [manualName, setManualName] = useState("");
  const [manualUnit, setManualUnit] = useState("ชิ้น");
  const [manualPrice, setManualPrice] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [pendingIssue, setPendingIssue] = useState<{ id: string; date: string; due: string } | null>(null);

  const customerTerm = useDebounce(customerSearch, 300);
  const salesmanTerm = useDebounce(salesmanSearch, 300);
  const productTerm = useDebounce(productSearch, 300);
  const customers = useQuery({
    queryKey: ["order-customers", customerTerm],
    queryFn: async () => (await api.get<CustomerRecord[]>("/customers", {
      params: { search: customerTerm, limit: 100, include_inactive: false },
    })).data,
  });
  const selectedCustomer = useQuery({
    queryKey: ["customer-by-id", customerId],
    queryFn: async () => (await api.get<CustomerRecord>(`/customers/${customerId}`)).data,
    enabled: Boolean(customerId),
  });
  const salesmen = useQuery({
    queryKey: ["order-salesmen", salesmanTerm],
    queryFn: async () => (await api.get<SalesmanRecord[]>("/salesmen", {
      params: { search: salesmanTerm, limit: 100, include_inactive: false },
    })).data,
  });
  const selectedSalesman = useQuery({
    queryKey: ["salesman-by-id", salesmanId],
    queryFn: async () => (await api.get<SalesmanRecord>(`/salesmen/${salesmanId}`)).data,
    enabled: Boolean(salesmanId),
  });
  const products = useCatalogItems({ search: productTerm, include_inactive: false, limit: 100 });
  const item = useCatalogItem(itemId);
  const units = useUnits(true);
  const sellable = item.data?.units.filter(u => u.is_active && u.is_sellable) ?? [];
  const pack = sellable.find(u => u.id === packageId);
  const cataloguePrice = priceOverride ?? pack?.selling_price ?? "";
  const frozen = busy || pendingIssue !== null;
  const customerOptions = customers.data ?? [];
  const salesmanOptions = salesmen.data ?? [];
  const selectedUnit = units.data?.find(u => u.id === pack?.unit_id);

  function addLine() {
    setError("");
    if (rows.length >= 1000) { setError("Maximum 1,000 lines per order."); return; }
    if (!validQuantity(quantity)) { setError("Enter a positive whole-number quantity."); return; }
    if (mode === "manual") {
      if (!manualName.trim() || !manualUnit.trim() || !validPrice(manualPrice)) {
        setError("Enter the service name, unit and valid selling price."); return;
      }
      setRows(old => [...old, {
        key: crypto.randomUUID(), itemId: null, unitId: null, name: manualName.trim(),
        code: null, unit: manualUnit.trim(), packagingCode: null, base: 1,
        quantity, price: manualPrice,
      }]);
      setManualName(""); setManualPrice("");
    } else {
      if (!item.data || !pack || !selectedUnit || !validPrice(cataloguePrice)) {
        setError("Select an item and selling unit, then enter its price."); return;
      }
      setRows(old => [...old, {
        key: crypto.randomUUID(), itemId: item.data!.id, unitId: pack.id,
        name: item.data!.name, code: item.data!.code, unit: selectedUnit.name_th,
        packagingCode: pack.packaging_code, base: pack.base_quantity,
        quantity, price: cataloguePrice,
      }]);
    }
    setQuantity("1");
  }
  function changeRow(key: string, value: Partial<Row>) {
    setRows(old => old.map(row => row.key === key ? { ...row, ...value } : row));
  }

  const validCredit = creditDays === "" || (/^\d+$/.test(creditDays) && Number(creditDays) <= maxQuantity);
  const validDiscount = discountType === "none" || (discountType === "percentage"
    ? validRate(discount) : /^\d{1,16}(\.\d{1,2})?$/.test(discount));
  const isValid = Boolean(customerId && orderDate && rows.length && validCredit
    && (!dueDate || dueDate >= orderDate) && validDiscount && (!vat || validRate(vatRate))
    && rows.every(row => validQuantity(row.quantity) && validPrice(row.price)));
  const payload: OrderInput = {
    customer_id: customerId, salesman_id: salesmanId || null,
    order_date: orderDate, due_date: dueDate || null,
    credit_days: creditDays === "" ? null : Number(creditDays),
    discount_type: discountType, discount_value: discountType === "none" ? "0" : discount,
    vat_enabled: vat, vat_rate: vat ? vatRate : "0", notes: notes.trim() || null,
    items: rows.map(row => ({
      ...(row.itemId && row.unitId
        ? { catalog_item_id: row.itemId, catalog_item_unit_id: row.unitId }
        : { item_name: row.name, unit_name: row.unit }),
      quantity: Number(row.quantity), unit_price: row.price,
    })),
  };
  const payloadText = JSON.stringify(payload);
  const debouncedPayload = useDebounce(payloadText, 350);
  const preview = useQuery({
    queryKey: ["sales-order-preview", debouncedPayload],
    queryFn: () => previewSalesOrder(JSON.parse(debouncedPayload) as OrderInput),
    enabled: isValid && payloadText === debouncedPayload && !frozen,
    retry: false,
    staleTime: 0,
    refetchOnWindowFocus: false,
  });
  const previewCurrent = isValid && payloadText === debouncedPayload && preview.isSuccess && !preview.isFetching;
  const totals = previewCurrent ? preview.data : undefined;
  const refreshLists = async () => {
    await Promise.all([
      qc.invalidateQueries({ queryKey: ["sales-orders"] }),
      qc.invalidateQueries({ queryKey: ["invoices"] }),
    ]);
  };

  async function save(issue: boolean) {
    if (lock.current || !totals || pendingIssue) return;
    if (issue && (orderDate > today() || totals.due_date < today())) {
      setError("Set an order date no later than today and a due date on or after today before issuing."); return;
    }
    if (issue && !window.confirm(`Issue invoice for ฿${money(totals.total_amount)}? Issued invoices cannot be edited.`)) return;
    lock.current = true; setBusy(true); setError("");
    try {
      const saved = await saveSalesOrder(payload, savedId);
      setSavedId(saved.id); setSavedNumber(saved.order_number);
      if (!issue) {
        await refreshLists();
        onFinish(`Draft ${saved.order_number} saved.`);
        return;
      }
      const context = { id: saved.id, date: today(), due: saved.due_date ?? totals.due_date };
      setPendingIssue(context);
      const invoice = await issueSalesInvoice(context.id, context.date, context.due);
      await refreshLists();
      onFinish(`Invoice ${invoice.invoice_number} issued successfully. Printing will be added in the PDF phase.`);
    } catch (err) {
      setError(errorText(err));
      void refreshLists();
    } finally { lock.current = false; setBusy(false); }
  }

  async function retryIssue() {
    if (!pendingIssue || lock.current) return;
    const context = pendingIssue;
    lock.current = true; setBusy(true); setError("");
    try {
      const invoice = await issueSalesInvoice(context.id, context.date, context.due);
      await refreshLists();
      onFinish(`Invoice ${invoice.invoice_number} issued successfully.`);
    } catch (err) { setError(errorText(err)); }
    finally { lock.current = false; setBusy(false); }
  }

  async function checkDraft() {
    if (!pendingIssue || lock.current) return;
    lock.current = true; setBusy(true); setError("");
    try {
      const saved = await getSalesOrder(pendingIssue.id);
      if (saved.status === "issued") {
        setError("This order was already issued. Use Retry issuance to retrieve the existing invoice.");
      } else {
        setPendingIssue(null);
        setError("The order is still a draft. You may edit and issue it again.");
      }
    } catch (err) { setError(errorText(err)); }
    finally { lock.current = false; setBusy(false); }
  }

  return <div className="space-y-4">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <Button type="button" variant="outline" disabled={busy} onClick={onBack}><ArrowLeft className="h-4 w-4" /> Orders</Button>
      <span className="text-sm text-slate-600">{savedNumber ?? "New order"}</span>
    </div>
    <fieldset disabled={frozen} className="min-w-0 space-y-4">
      <section className={panel}>
        <h2 className="mb-3 text-lg font-semibold text-[#163653]">Customer and payment terms</h2>
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="space-y-1 text-sm">Find customer<Input className={field} value={customerSearch} onChange={e => setCustomerSearch(e.target.value)} placeholder="Code, name or phone" /></label>
          <label className="space-y-1 text-sm">Customer *
            <select className={field} value={customerId} onChange={e => { setCustomerId(e.target.value); setDueDate(""); setCreditDays(""); }}>
              <option value="">Select customer</option>
              {customerId && !customerOptions.some(c => c.id === customerId) && <option value={customerId}>{selectedCustomer.data?.name ?? "Selected customer"}</option>}
              {customerOptions.map(c => <option key={c.id} value={c.id}>{c.code} — {c.name}</option>)}
            </select>
          </label>
          <label className="space-y-1 text-sm">Find salesman<Input className={field} value={salesmanSearch} onChange={e => setSalesmanSearch(e.target.value)} placeholder="Code or name" /></label>
          <label className="space-y-1 text-sm">Salesman
            <select className={field} value={salesmanId} onChange={e => setSalesmanId(e.target.value)}>
              <option value="">Direct company sale</option>
              {salesmanId && !salesmanOptions.some(s => s.id === salesmanId) && <option value={salesmanId}>{selectedSalesman.data?.name ?? "Selected salesman"}</option>}
              {salesmanOptions.map(s => <option key={s.id} value={s.id}>{s.code} — {s.name}{s.region ? ` · ${s.region}` : ""}</option>)}
            </select>
          </label>
          <label className="space-y-1 text-sm">Order date<Input className={field} type="date" value={orderDate} onChange={e => setOrderDate(e.target.value)} /></label>
          <label className="space-y-1 text-sm">Credit days<Input className={field} inputMode="numeric" value={creditDays} placeholder={String(selectedCustomer.data?.credit_days ?? 0)} onChange={e => { setCreditDays(e.target.value); setDueDate(""); }} /></label>
          <label className="space-y-1 text-sm">Due date (optional override)<Input className={field} type="date" min={orderDate} value={dueDate} onChange={e => setDueDate(e.target.value)} /></label>
          <div className="self-end text-sm text-slate-600">Calculated due date: {totals?.due_date ?? "—"}</div>
        </div>
        {(customers.isError || salesmen.isError) && <p role="alert" className="mt-2 text-red-700">Unable to load customers or salesmen. <Button type="button" variant="outline" onClick={() => { void customers.refetch(); void salesmen.refetch(); }}>Retry</Button></p>}
      </section>

      <section className={panel}>
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-lg font-semibold text-[#163653]">Add item</h2>
          <div className="flex gap-2">
            <Button type="button" className={mode === "catalogue" ? primary : ""} variant={mode === "catalogue" ? "default" : "outline"} onClick={() => setMode("catalogue")}>Product / saved service</Button>
            <Button type="button" className={mode === "manual" ? primary : ""} variant={mode === "manual" ? "default" : "outline"} onClick={() => setMode("manual")}>Manual service</Button>
          </div>
        </div>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {mode === "catalogue" ? <>
            <label className="space-y-1 text-sm sm:col-span-2">Search catalogue<Input className={field} value={productSearch} onChange={e => setProductSearch(e.target.value)} placeholder="Code or product name" /></label>
            <label className="space-y-1 text-sm sm:col-span-2">Item
              <select className={field} value={itemId} onChange={e => { setItemId(e.target.value); setPackageId(""); setPriceOverride(null); }}>
                <option value="">Select product or service</option>
                {itemId && !products.data?.some(p => p.id === itemId) && <option value={itemId}>{item.data?.name ?? "Selected item"}</option>}
                {products.data?.map(p => <option key={p.id} value={p.id}>{p.code} — {p.name}</option>)}
              </select>
            </label>
            <label className="space-y-1 text-sm sm:col-span-2">Selling unit
              <select className={field} value={packageId} onChange={e => { setPackageId(e.target.value); setPriceOverride(null); }}>
                <option value="">Select unit</option>
                {sellable.map(u => <option key={u.id} value={u.id}>{units.data?.find(d => d.id === u.unit_id)?.name_th ?? u.packaging_code} · {u.packaging_code} · {u.base_quantity} base units</option>)}
              </select>
            </label>
          </> : <>
            <label className="space-y-1 text-sm sm:col-span-2">Service name<Input className={field} maxLength={255} value={manualName} onChange={e => setManualName(e.target.value)} placeholder="บริการชุบสีทอง" /></label>
            <label className="space-y-1 text-sm sm:col-span-2">Billing unit<Input className={field} maxLength={100} value={manualUnit} onChange={e => setManualUnit(e.target.value)} /></label>
          </>}
          <label className="space-y-1 text-sm">Quantity<Input className={field} inputMode="numeric" value={quantity} onChange={e => setQuantity(e.target.value)} /></label>
          <label className="space-y-1 text-sm">Price per selected unit (฿)<Input className={field} inputMode="decimal" value={mode === "catalogue" ? cataloguePrice : manualPrice} onChange={e => mode === "catalogue" ? setPriceOverride(e.target.value) : setManualPrice(e.target.value)} placeholder="0.00" /></label>
        </div>
        {mode === "catalogue" && (products.isError || item.isError || units.isError) && <p role="alert" className="mt-2 text-sm text-red-700">Unable to load catalogue data.</p>}
        {mode === "catalogue" && itemId && item.data && !sellable.length && <p className="mt-2 text-sm text-amber-700">This item has no active selling units.</p>}
        <div className="mt-3 flex justify-end"><Button type="button" className={primary} onClick={addLine}><Plus className="h-4 w-4"/> Add to order</Button></div>
      </section>

      <section className={panel}>
        <h2 className="mb-3 text-lg font-semibold text-[#163653]">Order items ({rows.length})</h2>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[580px] text-left text-sm">
            <thead className="border-b bg-slate-50 text-slate-600"><tr>{["Item", "Unit", "Quantity", "Price (฿)", "Amount (฿)", ""].map((h,i) => <th key={i} className="p-2">{h}</th>)}</tr></thead>
            <tbody>
              {rows.map((row, index) => <tr key={row.key} className="border-b">
                <td className="p-2 font-medium">{row.name}<span className="block text-xs font-normal text-slate-500">{row.code ?? "Manual service"}</span></td>
                <td className="p-2">{row.unit}<span className="block text-xs text-slate-500">{row.packagingCode}</span></td>
                <td className="p-2"><Input aria-label={`Quantity line ${index+1}`} className="w-20" inputMode="numeric" value={row.quantity} onChange={e => changeRow(row.key, { quantity: e.target.value })}/></td>
                <td className="p-2"><Input aria-label={`Price line ${index+1}`} className="w-28" inputMode="decimal" value={row.price} onChange={e => changeRow(row.key, { price: e.target.value })}/></td>
                <td className="p-2 tabular-nums">{totals?.items[index]?.line_subtotal !== undefined ? money(totals.items[index].line_subtotal) : "—"}</td>
                <td className="p-2"><Button type="button" variant="ghost" size="sm" aria-label={`Remove line ${index+1}`} onClick={() => setRows(old => old.filter(r => r.key !== row.key))}><Trash2 className="h-4 w-4 text-red-600"/></Button></td>
              </tr>)}
              {!rows.length && <tr><td colSpan={6} className="p-8 text-center text-slate-500">Add a product or service to begin.</td></tr>}
            </tbody>
          </table>
        </div>
        <p className="mt-2 text-xs text-slate-500">Quantity always uses the selected selling unit. No automatic packaging conversion.</p>
      </section>

      <div className="grid gap-4 lg:grid-cols-2">
        <section className={panel}>
          <h2 className="mb-3 text-lg font-semibold text-[#163653]">Discount and VAT</h2>
          <div className="space-y-3">
            <label className="block space-y-1 text-sm">Overall discount<select className={field} value={discountType} onChange={e => { setDiscountType(e.target.value as DiscountType); setDiscount("0"); }}><option value="none">No discount</option><option value="amount">Fixed amount (฿)</option><option value="percentage">Percentage (%)</option></select></label>
            {discountType !== "none" && <label className="block space-y-1 text-sm">Discount value<Input className={field} inputMode="decimal" value={discount} onChange={e => setDiscount(e.target.value)} /></label>}
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="accent-[#163653]" checked={vat} onChange={e => { setVat(e.target.checked); if (e.target.checked && vatRate === "0") setVatRate("7"); }}/> Apply VAT</label>
            {vat && <label className="block space-y-1 text-sm">VAT percentage<Input className={field} inputMode="decimal" value={vatRate} onChange={e => setVatRate(e.target.value)}/></label>}
            <label className="block space-y-1 text-sm">Notes<textarea className={field} rows={3} maxLength={5000} value={notes} onChange={e => setNotes(e.target.value)}/></label>
          </div>
        </section>
        <section className={panel}>
          <h2 className="mb-3 text-lg font-semibold text-[#163653]">Order summary</h2>
          {!isValid ? <p className="text-sm text-slate-500">Select a customer, add items and enter valid quantities, prices and terms.</p>
            : preview.isError && payloadText === debouncedPayload ? <div role="alert" className="space-y-2 text-sm text-red-700">{errorText(preview.error)}<Button type="button" variant="outline" onClick={() => void preview.refetch()}>Recalculate</Button></div>
            : !totals ? <p className="flex gap-2 text-sm text-slate-500"><Loader2 className="h-4 w-4 animate-spin"/> Calculating...</p>
            : <div className="space-y-3 text-sm">
              <div className="flex justify-between"><span>Subtotal</span><span>฿{money(totals.subtotal)}</span></div>
              <div className="flex justify-between"><span>Overall discount</span><span>−฿{money(totals.discount_amount)}</span></div>
              <div className="flex justify-between"><span>VAT ({totals.vat_rate}%)</span><span>฿{money(totals.tax_amount)}</span></div>
              <div className="flex items-center justify-between rounded-lg bg-slate-100 p-3 text-[#163653]"><strong>Grand total</strong><strong className="text-xl tabular-nums">฿{money(totals.total_amount)}</strong></div>
              <p className="text-xs text-slate-500">Calculated by the PTBiz backend.</p>
            </div>}
        </section>
      </div>
    </fieldset>
    {error && <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">{error}</p>}
    {pendingIssue && <div className="space-y-2 rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900">
      <p>The draft was saved. Invoice issuance may have succeeded even if the response failed. Retry using this same order, or check its status before editing.</p>
      <div className="flex flex-wrap gap-2"><Button type="button" disabled={busy} onClick={() => void retryIssue()}>Retry issuance</Button><Button type="button" disabled={busy} variant="outline" onClick={() => void checkDraft()}>Check order status</Button></div>
    </div>}
    <div className="flex flex-wrap justify-end gap-2 rounded-lg border bg-white p-3">
      <Button type="button" variant="outline" disabled={busy} onClick={onBack}>Close</Button>
      <Button type="button" variant="outline" disabled={!totals || frozen} onClick={() => void save(false)}>Save draft</Button>
      <Button type="button" className={primary} disabled={!totals || frozen} onClick={() => void save(true)}><FileText className="h-4 w-4"/> {busy ? "Working..." : "Issue invoice"}</Button>
    </div>
  </div>;
}

export default function OrdersPage() {
  const qc = useQueryClient();
  const [search, setSearch] = useState("");
  const term = useDebounce(search, 300);
  const [filter, setFilter] = useState<"" | OrderStatus>("");
  const [page, setPage] = useState(0);
  const [editing, setEditing] = useState<string | null>(null);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [deleting, setDeleting] = useState<string | null>(null);
  const list = useQuery({
    queryKey: ["sales-orders", "list", term, filter, page],
    queryFn: () => listSalesOrders({ search: term || undefined, status: filter || undefined, skip: page * 25, limit: 26 }),
  });
  const detail = useQuery({
    queryKey: ["sales-orders", "detail", editing],
    queryFn: () => getSalesOrder(editing!),
    enabled: Boolean(editing && editing !== "new"),
    refetchOnWindowFocus: false,
  });
  function finish(text: string) {
    setMessage(text); setEditing(null); setPage(0);
  }
  async function removeDraft(id: string) {
    if (deleting || !window.confirm("Permanently delete this unissued draft?")) return;
    setDeleting(id); setError("");
    try {
      await deleteSalesOrder(id);
      await qc.invalidateQueries({ queryKey: ["sales-orders"] });
      setMessage("Draft deleted.");
      setPage(0);
    } catch (err) { setError(errorText(err)); }
    finally { setDeleting(null); }
  }
  if (editing !== null) return <div className="space-y-4">
    <header><h1 className="text-2xl font-semibold text-[#163653]">{editing === "new" ? "New Sales Order" : "Edit Sales Order"}</h1><p className="text-sm text-slate-600">Create, preview and issue a transaction.</p></header>
    {editing === "new" ? <Editor key="new" onBack={() => setEditing(null)} onFinish={finish}/>
      : detail.isError ? <div role="alert">{errorText(detail.error)} <Button onClick={() => setEditing(null)}>Back</Button></div>
      : detail.data?.status === "issued" ? <div className={panel}>This order has already been issued. <Button variant="outline" onClick={() => setEditing(null)}>Back</Button></div>
      : detail.data ? <Editor key={detail.data.id} existing={detail.data} onBack={() => setEditing(null)} onFinish={finish}/>
      : <p>Loading order...</p>}
  </div>;
  const rows = list.data?.slice(0,25) ?? [];
  return <div className="space-y-5">
    <header className="flex flex-wrap items-center justify-between gap-3"><div><h1 className="text-2xl font-semibold text-[#163653]">Sales Orders</h1><p className="text-sm text-slate-600">Create orders and issue invoices.</p></div><Button className={primary} onClick={() => { setMessage(""); setError(""); setEditing("new"); }}><Plus className="h-4 w-4"/> New order</Button></header>
    {message && <p role="status" className="rounded border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800">{message}</p>}
    {error && <p role="alert" className="rounded bg-red-50 p-3 text-red-800">{error}</p>}
    <section className={panel}>
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <div className="flex max-w-sm flex-1 items-center gap-2"><Search className="h-4 w-4 text-slate-500"/><Input value={search} maxLength={255} placeholder="Order number or customer" onChange={e => { setSearch(e.target.value); setPage(0); }}/></div>
        <select aria-label="Order status" className="rounded-md border border-slate-300 bg-white p-2 text-sm text-slate-900" value={filter} onChange={e => { setFilter(e.target.value as "" | OrderStatus); setPage(0); }}><option value="">All orders</option><option value="draft">Drafts</option><option value="issued">Issued</option></select>
        <Button variant="outline" onClick={() => void list.refetch()}>Refresh</Button>
      </div>
      {list.isError ? <p role="alert" className="text-red-700">{errorText(list.error)}</p> : list.isPending ? <p>Loading orders...</p> :
        <div className="overflow-x-auto">
          <table className="w-full min-w-[620px] text-left text-sm">
            <thead className="border-b bg-slate-50 text-slate-600"><tr>{["Order", "Customer", "Date", "Total (฿)", "Status", "Actions"].map(h => <th key={h} className="p-3">{h}</th>)}</tr></thead>
            <tbody>{rows.map(row => <tr key={row.id} className="border-b">
              <td className="p-3 font-medium">{row.order_number}</td>
              <td className="p-3"><CustomerLabel id={row.customer_id}/></td>
              <td className="p-3">{row.order_date}</td>
              <td className="p-3 tabular-nums">{money(row.total_amount)}</td>
              <td className="p-3">{row.status === "draft" ? <span className="rounded bg-amber-50 px-2 py-1 text-amber-800">Draft</span> : <span className="rounded bg-emerald-50 px-2 py-1 text-emerald-800">Issued</span>}</td>
              <td className="p-3">{row.status === "draft" ? <div className="flex gap-1"><Button size="sm" variant="outline" disabled={deleting !== null} onClick={() => setEditing(row.id)}>Edit</Button><Button size="sm" variant="ghost" aria-label="Delete draft" disabled={deleting !== null} onClick={() => void removeDraft(row.id)}><Trash2 className="h-4 w-4 text-red-600"/></Button></div> : <span className="text-xs text-slate-500">Finalized</span>}</td>
            </tr>)}
            {!rows.length && <tr><td colSpan={6} className="p-8 text-center text-slate-500">No orders found.</td></tr>}</tbody>
          </table>
        </div>}
      <div className="mt-4 flex items-center justify-between"><span className="text-sm">Page {page+1}</span><div className="flex gap-2"><Button variant="outline" disabled={page === 0 || list.isFetching} onClick={() => setPage(p => p-1)}>Previous</Button><Button variant="outline" disabled={(list.data?.length ?? 0) <= 25 || list.isFetching || term !== search} onClick={() => setPage(p => p+1)}>Next</Button></div></div>
    </section>
  </div>;
}
