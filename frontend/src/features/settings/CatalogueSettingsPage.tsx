import { useState } from "react";
import type { FormEvent } from "react";
import { Plus, Pencil } from "lucide-react";
import PageHeader from "@/components/shared/PageHeader";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { useCategories, useCreateCategory, useUpdateCategory } from "@/hooks/useCategories";
import { useUnits, useCreateUnit, useUpdateUnit } from "@/hooks/useUnits";
import { getApiErrorMessage } from "@/utils/apiError";
import type { Category, Unit } from "@/types/catalog";

type Draft = { kind: "category" | "unit"; id?: string; name: string; description: string; code: string; thai: string; english: string; active: boolean };
const blank = (kind: Draft["kind"]): Draft => ({ kind, name: "", description: "", code: "", thai: "", english: "", active: true });
const inputClass = "border-slate-300 bg-white text-slate-900";

export default function CatalogueSettingsPage() {
  const categories = useCategories(true);
  const units = useUnits(true);
  const createCategory = useCreateCategory();
  const updateCategory = useUpdateCategory();
  const createUnit = useCreateUnit();
  const updateUnit = useUpdateUnit();
  const [draft, setDraft] = useState<Draft | null>(null);
  const [error, setError] = useState("");
  const pending = createCategory.isPending || updateCategory.isPending || createUnit.isPending || updateUnit.isPending;
  function open(value: Draft) { setError(""); setDraft(value); }
  function change(value: Partial<Draft>) { setDraft(old => old ? { ...old, ...value } : old); }
  function editCategory(c: Category) { open({ ...blank("category"), id: c.id, name: c.name, description: c.description ?? "", active: c.is_active }); }
  function editUnit(u: Unit) { open({ ...blank("unit"), id: u.id, code: u.code, thai: u.name_th, english: u.name_en, active: u.is_active }); }
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!draft || pending) return;
    setError("");
    try {
      if (draft.kind === "category") {
        if (!draft.name.trim()) throw new Error("Category name is required.");
        const data = { name: draft.name.trim(), description: draft.description.trim() || null };
        if (draft.id) await updateCategory.mutateAsync({ categoryId: draft.id, data: { ...data, is_active: draft.active } });
        else await createCategory.mutateAsync(data);
      } else {
        if (!draft.code.trim() || !draft.thai.trim() || !draft.english.trim()) throw new Error("All unit fields are required.");
        const data = { code: draft.code.trim().toUpperCase(), name_th: draft.thai.trim(), name_en: draft.english.trim() };
        if (draft.id) await updateUnit.mutateAsync({ unitId: draft.id, data: { name_th: data.name_th, name_en: data.name_en } });
        else await createUnit.mutateAsync(data);
      }
      setDraft(null);
    } catch (e) { setError(getApiErrorMessage(e)); }
  }
  return <div className="space-y-6">
    <PageHeader title="Catalogue Settings" description="Manage categories and global unit definitions." />
    <section className="space-y-4 rounded-xl border bg-white p-5">
      <div className="flex items-center justify-between gap-3"><h2 className="font-semibold">Categories</h2><Button onClick={() => open(blank("category"))}><Plus className="h-4 w-4" /> Add Category</Button></div>
      {categories.isPending ? <p>Loading categories...</p> : categories.isError ? <div role="alert">{getApiErrorMessage(categories.error)} <Button variant="outline" onClick={() => void categories.refetch()}>Retry</Button></div> : <div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead><tr className="border-b text-slate-500"><th className="p-3">Name</th><th className="p-3">Description</th><th className="p-3">Status</th><th className="p-3">Actions</th></tr></thead><tbody>{categories.data?.map(c => <tr key={c.id} className="border-b"><td className="p-3 font-medium">{c.name}</td><td className="p-3">{c.description || "—"}</td><td className="p-3">{c.is_active ? "Active" : "Inactive"}</td><td className="p-3"><Button variant="ghost" size="sm" aria-label={`Edit ${c.name}`} onClick={() => editCategory(c)}><Pencil className="h-4 w-4" /></Button></td></tr>)}</tbody></table>{!categories.data?.length && <p className="p-4 text-slate-500">No categories yet.</p>}</div>}
    </section>
    <section className="space-y-4 rounded-xl border bg-white p-5">
      <div className="flex items-center justify-between gap-3"><h2 className="font-semibold">Unit definitions</h2><Button onClick={() => open(blank("unit"))}><Plus className="h-4 w-4" /> Add Unit</Button></div>
      {units.isPending ? <p>Loading units...</p> : units.isError ? <div role="alert">{getApiErrorMessage(units.error)} <Button variant="outline" onClick={() => void units.refetch()}>Retry</Button></div> : <div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead><tr className="border-b text-slate-500"><th className="p-3">Code</th><th className="p-3">Thai</th><th className="p-3">English</th><th className="p-3">Status</th><th className="p-3">Actions</th></tr></thead><tbody>{units.data?.map(u => <tr key={u.id} className="border-b"><td className="p-3 font-medium">{u.code}</td><td className="p-3">{u.name_th}</td><td className="p-3">{u.name_en}</td><td className="p-3">{u.is_active ? "Active" : "Inactive"}</td><td className="p-3"><Button variant="ghost" size="sm" aria-label={`Edit ${u.code}`} onClick={() => editUnit(u)}><Pencil className="h-4 w-4" /></Button></td></tr>)}</tbody></table>{!units.data?.length && <p className="p-4 text-slate-500">No units yet.</p>}</div>}
    </section>
    <Dialog open={draft !== null} onOpenChange={value => { if (!value && !pending) setDraft(null); }}><DialogContent className="max-h-[90dvh] overflow-y-auto border border-slate-200 bg-white text-slate-900 shadow-xl"><DialogHeader><DialogTitle>{draft?.id ? "Edit" : "Add"} {draft?.kind === "category" ? "Category" : "Unit"}</DialogTitle><DialogDescription>Update catalogue reference data.</DialogDescription></DialogHeader>
      {draft && <form onSubmit={save} className="space-y-4"><fieldset disabled={pending} className="space-y-4">
        {draft.kind === "category" ? <><label className="block space-y-2 text-sm">Category name<Input className={inputClass} required maxLength={150} value={draft.name} onChange={e => change({ name: e.target.value })} /></label><label className="block space-y-2 text-sm">Description<textarea className="w-full rounded-md border border-slate-300 bg-white p-2" maxLength={2000} value={draft.description} onChange={e => change({ description: e.target.value })} /></label>{draft.id && <label className="flex gap-2 text-sm"><input type="checkbox" checked={draft.active} onChange={e => change({ active: e.target.checked })} /> Active category</label>}</> : <><label className="block space-y-2 text-sm">Unit code<Input className={inputClass} required maxLength={30} disabled={Boolean(draft.id)} value={draft.code} onChange={e => change({ code: e.target.value })} /></label><label className="block space-y-2 text-sm">Thai name<Input className={inputClass} required maxLength={100} value={draft.thai} onChange={e => change({ thai: e.target.value })} /></label><label className="block space-y-2 text-sm">English name<Input className={inputClass} required maxLength={100} value={draft.english} onChange={e => change({ english: e.target.value })} /></label></>}
      </fieldset>{error && <p role="alert" className="rounded-md bg-red-50 p-3 text-sm text-red-700">{error}</p>}<div className="flex justify-end gap-2"><Button type="button" variant="outline" disabled={pending} onClick={() => setDraft(null)}>Cancel</Button><Button type="submit" disabled={pending}>{pending ? "Saving..." : "Save"}</Button></div></form>}
    </DialogContent></Dialog>
  </div>;
}
