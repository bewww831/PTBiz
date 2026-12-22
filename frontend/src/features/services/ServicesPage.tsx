import { useState } from "react";
import type { FormEvent } from "react";
import PageHeader from "@/components/shared/PageHeader";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { useCatalogItems, useCatalogItem, useCreateCatalogItem, useUpdateCatalogItem, useUpdateCatalogItemUnit } from "@/hooks/useCatalog";
import { useCategories } from "@/hooks/useCategories";
import { useUnits } from "@/hooks/useUnits";
import { useDebounce } from "@/hooks/useDebounce";
import { getApiErrorMessage } from "@/utils/apiError";
import type { CatalogItemFull } from "@/types/catalog";

const field = "w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900";
const PAGE_SIZE = 25;

function ServiceForm({ item, onClose }: { item?: CatalogItemFull; onClose: () => void }) {
  const existing = item?.units[0];
  const [code, setCode] = useState(item?.code ?? "");
  const [name, setName] = useState(item?.name ?? "");
  const [description, setDescription] = useState(item?.description ?? "");
  const [category, setCategory] = useState(item?.category_id ?? "");
  const [unitId, setUnitId] = useState(existing?.unit_id ?? "");
  const [price, setPrice] = useState(existing?.selling_price ?? "");
  const [active, setActive] = useState(item?.is_active ?? true);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState("");
  const categories = useCategories(true);
  const units = useUnits(true);
  const create = useCreateCatalogItem();
  const update = useUpdateCatalogItem();
  const updateUnit = useUpdateCatalogItemUnit();
  const busy = create.isPending || update.isPending || updateUnit.isPending;
  const selectedUnit = unitId || (!item ? units.data?.find(u => u.code === "PCS" && u.is_active)?.id ?? "" : "");
  const priceValue = price.trim() || null;
  async function submit(e: FormEvent<HTMLFormElement>, pricing = false) {
    e.preventDefault();
    if (busy) return;
    setError(""); setSaved("");
    try {
      if (pricing || !item) {
        const unit = units.data?.find(u => u.id === selectedUnit && u.is_active);
        if (!unit) throw new Error("Select an active billing unit.");
        if (priceValue !== null && !/^\d{1,14}(\.\d{1,4})?$/.test(priceValue)) throw new Error("Enter a non-negative price with up to four decimal places, or leave blank.");
        if (pricing && item) {
          if (!existing) throw new Error("This service has no billing unit.");
          await updateUnit.mutateAsync({ itemId: item.id, itemUnitId: existing.id, data: { unit_id: unit.id, selling_price: priceValue } });
          setSaved("Billing unit and price saved."); return;
        }
        if (!item) {
          if (!code.trim() || !name.trim()) throw new Error("Code and name are required.");
          await create.mutateAsync({ code: code.trim().toUpperCase(), name: name.trim(), description: description.trim() || null, category_id: category || null, item_type: "service", units: [{ unit_id: unit.id, packaging_code: unit.code, quantity_per_parent: 1, parent_packaging_code: null, selling_price: priceValue, is_sellable: true }] });
          onClose(); return;
        }
      }
      if (item) {
        if (!code.trim() || !name.trim()) throw new Error("Code and name are required.");
        await update.mutateAsync({ itemId: item.id, data: { code: code.trim().toUpperCase(), name: name.trim(), description: description.trim() || null, ...(category !== (item.category_id ?? "") ? { category_id: category || null } : {}), is_active: active } });
        setSaved("Service information saved.");
      }
    } catch (err) { setError(getApiErrorMessage(err)); }
  }
  const billingFields = <>
    <label className="block space-y-1"><span>Billing unit</span><select className={field} value={selectedUnit} onChange={e => setUnitId(e.target.value)} required><option value="">Select unit</option>{units.data?.filter(u => u.is_active && u.code !== "DOZEN").map(u => <option key={u.id} value={u.id}>{u.name_th} — {u.name_en}</option>)}</select></label>
    <label className="block space-y-1"><span>Default price (THB)</span><Input className={field} inputMode="decimal" value={price} onChange={e => setPrice(e.target.value)} placeholder="Leave blank for negotiated pricing" /></label>
    <p className="text-xs text-slate-500">A blank price means quotation required, not free of charge.</p>
  </>;
  return <div className="space-y-5">
    {(categories.isError || units.isError) && <p role="alert" className="text-red-700">Reference data could not be loaded. <Button variant="outline" onClick={() => { void categories.refetch(); void units.refetch(); }}>Retry</Button></p>}
    <form onSubmit={e => void submit(e)} className="space-y-4">
      <fieldset disabled={busy} className="space-y-3">
        <label className="block space-y-1"><span>Service code</span><Input className={field} required maxLength={50} value={code} onChange={e => setCode(e.target.value)} /></label>
        <label className="block space-y-1"><span>Service name</span><Input className={field} required maxLength={255} value={name} onChange={e => setName(e.target.value)} /></label>
        <label className="block space-y-1"><span>Category</span><select className={field} value={category} disabled={categories.isPending || categories.isError} onChange={e => setCategory(e.target.value)}><option value="">Uncategorized</option>{categories.data?.filter(c => c.is_active || c.id === item?.category_id).map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
        <label className="block space-y-1"><span>Description</span><textarea className={field} maxLength={5000} value={description} onChange={e => setDescription(e.target.value)} /></label>
        {item ? <label className="flex gap-2"><input type="checkbox" checked={active} onChange={e => setActive(e.target.checked)} /> Active service</label> : billingFields}
        <Button type="submit" disabled={busy || (!item && (units.isPending || units.isError))}>{busy ? "Saving..." : item ? "Save information" : "Create service"}</Button>
      </fieldset>
    </form>
    {item && <form onSubmit={e => void submit(e, true)} className="space-y-3 border-t pt-4"><h3 className="font-semibold">Billing unit & price</h3><fieldset disabled={busy || units.isPending || units.isError} className="space-y-3">{billingFields}<Button type="submit">Save billing settings</Button></fieldset></form>}
    {error && <p role="alert" className="rounded bg-red-50 p-3 text-sm text-red-700">{error}</p>}
    {saved && <p role="status" className="rounded bg-emerald-50 p-3 text-sm text-emerald-800">{saved}</p>}
    <div className="flex justify-end"><Button variant="outline" disabled={busy} onClick={onClose}>Close</Button></div>
  </div>;
}

export default function ServicesPage() {
  const [search, setSearch] = useState("");
  const [all, setAll] = useState(false);
  const [page, setPage] = useState(0);
  const [selected, setSelected] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const term = useDebounce(search, 300);
  const list = useCatalogItems({ item_type: "service", search: term.trim() || undefined, include_inactive: all, skip: page * PAGE_SIZE, limit: PAGE_SIZE + 1 });
  const detail = useCatalogItem(open ? selected ?? "" : "");
  const rows = list.data ?? [];
  return <div className="space-y-6">
    <PageHeader title="Services" description="Manage reusable services and negotiated or standard billing prices." actions={<Button onClick={() => { setSelected(null); setOpen(true); }}>Add Service</Button>} />
    <div className="space-y-4 rounded-lg border bg-white p-5 text-slate-900">
      <div className="flex flex-wrap items-center gap-3"><Input className="max-w-sm" placeholder="Search service code or name" value={search} onChange={e => { setSearch(e.target.value); setPage(0); }} /><label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={all} onChange={e => { setAll(e.target.checked); setPage(0); }} /> Include inactive</label><Button variant="outline" onClick={() => void list.refetch()}>Refresh</Button></div>
      {list.isPending ? <p>Loading services...</p> : list.isError ? <p role="alert" className="text-red-700">{getApiErrorMessage(list.error)}</p> : <div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead><tr className="border-b"><th className="p-3">Code</th><th className="p-3">Service name</th><th className="p-3">Status</th><th className="p-3">Actions</th></tr></thead><tbody>{rows.slice(0, PAGE_SIZE).map(s => <tr key={s.id} className="border-b"><td className="p-3 font-medium">{s.code}</td><td className="p-3">{s.name}</td><td className="p-3">{s.is_active ? "Active" : "Inactive"}</td><td className="p-3"><Button size="sm" variant="outline" onClick={() => { setSelected(s.id); setOpen(true); }}>View / Edit</Button></td></tr>)}{rows.length === 0 && <tr><td colSpan={4} className="p-8 text-center text-slate-500">No services found.</td></tr>}</tbody></table></div>}
      <div className="flex items-center justify-between"><span className="text-sm">Page {page + 1}</span><div className="flex gap-2"><Button variant="outline" disabled={page === 0 || list.isFetching} onClick={() => setPage(p => Math.max(0, p - 1))}>Previous</Button><Button variant="outline" disabled={rows.length <= PAGE_SIZE || list.isFetching || term !== search} onClick={() => setPage(p => p + 1)}>Next</Button></div></div>
    </div>
    <Dialog open={open} onOpenChange={setOpen}><DialogContent className="max-h-[90dvh] w-[95vw] overflow-y-auto border bg-white text-slate-900 shadow-xl sm:max-w-2xl"><DialogHeader><DialogTitle>{selected ? "Edit Service" : "Add Service"}</DialogTitle><DialogDescription>Configure a reusable service and its billing unit.</DialogDescription></DialogHeader>{open && (selected ? detail.isError ? <div><p role="alert">{getApiErrorMessage(detail.error)}</p><Button onClick={() => void detail.refetch()}>Retry</Button></div> : detail.data ? <ServiceForm key={selected} item={detail.data} onClose={() => setOpen(false)} /> : <p>Loading service...</p> : <ServiceForm key="new" onClose={() => setOpen(false)} />)}</DialogContent></Dialog>
  </div>;
}
