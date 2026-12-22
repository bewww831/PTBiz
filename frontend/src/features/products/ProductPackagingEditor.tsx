import { useState } from "react";
import type { FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useUnits } from "@/hooks/useUnits";
import { useCreateCatalogItemUnit, useUpdateCatalogItemUnit } from "@/hooks/useCatalog";
import { getApiErrorMessage } from "@/utils/apiError";
import type { CatalogItemFull, CatalogItemUnit, Unit } from "@/types/catalog";

const MAX = 2147483647;
const field = "h-10 w-full rounded-md border border-slate-300 bg-white px-3 text-sm text-slate-900";

function PackagingForm({ product, units, existing, onClose, onBusy }: {
  product: CatalogItemFull;
  units: Unit[];
  existing?: CatalogItemUnit;
  onClose: () => void;
  onBusy: (busy: boolean) => void;
}) {
  const root = product.units.find(u => !u.parent_item_unit_id);
  const [unitId, setUnitId] = useState(existing?.unit_id ?? "");
  const [parentId, setParentId] = useState(existing?.parent_item_unit_id ?? (existing ? "" : root?.id ?? ""));
  const [quantity, setQuantity] = useState(String(existing?.quantity_per_parent ?? 1));
  const [price, setPrice] = useState(existing?.selling_price ?? "");
  const [sellable, setSellable] = useState(existing?.is_sellable ?? true);
  const [active, setActive] = useState(existing?.is_active ?? true);
  const [error, setError] = useState("");
  const create = useCreateCatalogItemUnit();
  const update = useUpdateCatalogItemUnit();
  const pending = create.isPending || update.isPending;
  const isRoot = existing ? !existing.parent_item_unit_id : !root;
  const definition = units.find(u => u.id === unitId);
  const name = (id: string) => units.find(u => u.id === id)?.name_th ?? "Unknown unit";
  function isDescendant(id: string): boolean {
    const seen = new Set<string>();
    let current = product.units.find(u => u.id === id);
    while (current) {
      if (current.id === existing?.id || seen.has(current.id)) return true;
      seen.add(current.id);
      current = product.units.find(u => u.id === current?.parent_item_unit_id);
    }
    return false;
  }
  const parents = product.units.filter(u => !isDescendant(u.id) && (u.is_active || u.id === parentId));
  const parent = parents.find(u => u.id === parentId);
  const base = isRoot ? 1 : Number(quantity) * (parent?.base_quantity ?? 0);
  function adjustDozen(nextUnit: string, nextParent: string) {
    const p = product.units.find(u => u.id === nextParent);
    if (units.find(u => u.id === nextUnit)?.code === "DOZEN" && p && 12 % p.base_quantity === 0) setQuantity(String(12 / p.base_quantity));
  }
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;
    setError("");
    const fail = (message: string) => setError(message);
    if (!definition || (active && !definition.is_active)) return fail("Select an active unit definition.");
    if (!isRoot && (!parent || (active && !parent.is_active))) return fail("Select a valid parent packaging unit.");
    if (!/^\d+$/.test(quantity) || !Number.isSafeInteger(base) || base < 1 || base > MAX) return fail("Enter a valid positive packaging quantity.");
    if (price.trim() && !/^\d{1,14}(\.\d{1,4})?$/.test(price.trim())) return fail("Enter a non-negative price with up to four decimal places.");
    if (active && sellable && !price.trim()) return fail("A sellable unit requires a price.");
    const next = { unit_id: unitId, parent_item_unit_id: isRoot ? null : parentId, quantity_per_parent: isRoot ? 1 : Number(quantity), selling_price: price.trim() || null, is_sellable: sellable };
    const proposed = product.units.map(u => u.id === existing?.id ? { ...u, ...next, is_active: active } : u);
    if (!existing) proposed.push({ ...next, id: "new", catalog_item_id: product.id, packaging_code: "", base_quantity: base, is_active: true, created_at: "", updated_at: "" });
    const byId = new Map(proposed.map(u => [u.id, u]));
    const roots = proposed.filter(u => !u.parent_item_unit_id);
    if (roots.length !== 1) return fail("Exactly one base unit is required.");
    const rootCode = units.find(u => u.id === roots[0].unit_id)?.code;
    const configurations = new Set<string>();
    for (const u of proposed) {
      let current: CatalogItemUnit | undefined = u;
      let total = 1;
      const seen = new Set<string>();
      while (current) {
        if (seen.has(current.id)) return fail("Circular packaging relationships are not allowed.");
        seen.add(current.id);
        total *= current.quantity_per_parent;
        if (!Number.isSafeInteger(total) || total < 1 || total > MAX) return fail("A dependent packaging quantity exceeds the allowed range.");
        const p: CatalogItemUnit | undefined = current.parent_item_unit_id ? byId.get(current.parent_item_unit_id) : undefined;
        if (current.parent_item_unit_id && !p) return fail("A parent packaging unit is missing.");
        if (current.is_active && p && !p.is_active) return fail("Deactivate or reassign dependent units first.");
        current = p;
      }
      if (units.find(d => d.id === u.unit_id)?.code === "DOZEN" && (total !== 12 || rootCode !== "PCS")) return fail("A dozen must contain exactly 12 pieces.");
      const key = JSON.stringify([u.unit_id, u.parent_item_unit_id, u.quantity_per_parent]);
      if (u.is_active && configurations.has(key)) return fail("This packaging configuration already exists.");
      if (u.is_active) configurations.add(key);
    }
    if (!proposed.some(u => u.is_active && u.is_sellable)) return fail("Keep at least one active sellable unit.");
    onBusy(true);
    try {
      if (existing) {
        await update.mutateAsync({ itemId: product.id, itemUnitId: existing.id, data: { ...next, is_active: active } });
      } else {
        const stem = definition.code + (!isRoot && definition.code !== "DOZEN" ? `-${quantity}` : "");
        let code = stem;
        let suffix = 2;
        while (product.units.some(u => u.packaging_code === code)) code = `${stem}-${suffix++}`;
        await create.mutateAsync({ itemId: product.id, data: { ...next, packaging_code: code } });
      }
      onClose();
    } catch (e) { setError(getApiErrorMessage(e)); }
    finally { onBusy(false); }
  }
  return <form onSubmit={save} className="space-y-4 rounded-lg border border-slate-300 bg-slate-50 p-4">
    <h3 className="font-semibold text-[#163653]">{existing ? `Edit ${name(existing.unit_id)}` : "Add packaging unit"}</h3>
    <fieldset disabled={pending} className="grid gap-3 sm:grid-cols-2">
      <label className="space-y-1 text-sm">Unit<select className={field} value={unitId} onChange={e => { setUnitId(e.target.value); adjustDozen(e.target.value, parentId); }}><option value="">Select unit</option>{units.filter(u => (u.is_active || u.id === unitId) && (!isRoot || u.code !== "DOZEN")).map(u => <option key={u.id} value={u.id}>{u.name_th} ({u.name_en})</option>)}</select></label>
      {!isRoot && <label className="space-y-1 text-sm">Contains unit<select className={field} value={parentId} onChange={e => { setParentId(e.target.value); adjustDozen(unitId, e.target.value); }}><option value="">Select parent</option>{parents.map(u => <option key={u.id} value={u.id}>{name(u.unit_id)} — {u.packaging_code} ({u.base_quantity} base units)</option>)}</select></label>}
      <label className="space-y-1 text-sm">Quantity per parent<Input className={field} type="number" min={1} max={MAX} step={1} disabled={isRoot} value={isRoot ? "1" : quantity} onChange={e => setQuantity(e.target.value)} /></label>
      <label className="space-y-1 text-sm">Selling price (THB)<Input className={field} inputMode="decimal" value={price} onChange={e => setPrice(e.target.value)} /></label>
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={sellable} onChange={e => setSellable(e.target.checked)} />Available for sale</label>
      {existing && <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={active} onChange={e => setActive(e.target.checked)} />Active packaging</label>}
    </fieldset>
    <p className="text-sm text-teal-800">Base quantity: {Number.isSafeInteger(base) && base > 0 ? base.toLocaleString() : "—"} {root ? name(root.unit_id) : "base units"}</p>
    {error && <p role="alert" className="rounded-md bg-red-50 p-3 text-sm text-red-700">{error}</p>}
    <div className="flex justify-end gap-2"><Button type="button" variant="outline" disabled={pending} onClick={onClose}>Cancel</Button><Button type="submit" disabled={pending} className="bg-[#163653] text-white">{pending ? "Saving..." : "Save packaging"}</Button></div>
  </form>;
}

export default function ProductPackagingEditor({ product, onBusy }: { product: CatalogItemFull; onBusy: (busy: boolean) => void }) {
  const query = useUnits(true);
  const [editing, setEditing] = useState<string | null>(null);
  const units = query.data ?? [];
  if (query.isPending) return <p>Loading units...</p>;
  if (query.isError) return <div><p role="alert">{getApiErrorMessage(query.error)}</p><Button onClick={() => void query.refetch()}>Try again</Button></div>;
  const selected = product.units.find(u => u.id === editing);
  return <div className="space-y-4">
    <p className="text-sm text-slate-500">Save each packaging unit separately. Other selling prices remain unchanged. Existing internal packaging codes are preserved.</p>
    {!product.is_active && <p className="rounded-md bg-amber-50 p-3 text-sm">Reactivate the product before editing its packaging.</p>}
    {[...product.units].sort((a,b) => a.base_quantity-b.base_quantity).map(u => <div key={u.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-white p-3">
      <div><p className="font-medium">{units.find(d => d.id === u.unit_id)?.name_th ?? "Unknown unit"}</p><p className="text-xs text-slate-500">{u.packaging_code} · {u.base_quantity} base units · {!u.is_active ? "Inactive" : u.is_sellable ? "Sellable" : "Internal only"}</p></div>
      <div className="flex items-center gap-3"><span className="text-sm">{u.selling_price === null ? "—" : `฿${u.selling_price}`}</span><Button type="button" variant="outline" disabled={editing !== null || !product.is_active} onClick={() => setEditing(u.id)}>Edit</Button></div>
    </div>)}
    {editing !== null ? <PackagingForm key={editing} product={product} units={units} existing={selected} onClose={() => setEditing(null)} onBusy={onBusy} /> : <Button type="button" variant="outline" disabled={!product.is_active || product.units.length >= 50} onClick={() => setEditing("new")}>+ Add packaging unit</Button>}
  </div>;
}
