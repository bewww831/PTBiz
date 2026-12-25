import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import api from "@/services/api";
import { getApiErrorMessage } from "@/utils/apiError";

type CopyKey = "delivery" | "reserve" | "accounting";
interface PrintSettings {
  delivery: string; reserve: string; accounting: string; enabled_copies: CopyKey[];
  receiver: string; delivery_person: string; authorized: string;
}
interface Company {
  name: string; name_th: string | null; address: string | null; tax_id: string | null;
  phone: string | null; fax: string | null; invoice_print: PrintSettings;
}
interface Settings { company: Company | null; revision: string; logo_exists: boolean }
const panel = "rounded-xl border border-slate-200 bg-white p-4 shadow-sm";
const field = "w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900";
const button = "rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-medium hover:bg-slate-50 disabled:opacity-50";
const primary = button + " !border-[#163653] !bg-[#163653] !text-white";
const order: CopyKey[] = ["delivery", "reserve", "accounting"];
const copyNames: Record<CopyKey, string> = { delivery: "Delivery", reserve: "Reserve", accounting: "Accounting" };
const empty: Company = {
  name: "", name_th: "", address: "", tax_id: "", phone: "", fax: "",
  invoice_print: { delivery: "ใบส่งของ", reserve: "ใบส่งของ(สำรอง)", accounting: "ใบบัญชี",
    enabled_copies: [...order], receiver: "ผู้รับสินค้า", delivery_person: "ผู้ส่งสินค้า", authorized: "ผู้มีอำนาจลงนาม" },
};
function CompanyForm({ data, refresh, onSaved }: { data: Settings; refresh: () => Promise<unknown>; onSaved: () => void }) {
  const [form, setForm] = useState<Company>(data.company ?? empty);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const print = form.invoice_print;
  function edit<K extends keyof Company>(key: K, value: Company[K]) {
    setForm(f => ({ ...f, [key]: value }));
  }
  function printEdit<K extends keyof PrintSettings>(key: K, value: PrintSettings[K]) {
    setForm(f => ({ ...f, invoice_print: { ...f.invoice_print, [key]: value } }));
  }
  async function save() {
    if (busy || !form.name.trim() || !print.enabled_copies.length) return;
    setBusy(true); setError("");
    try {
      const result = await api.put<Settings>("/company-settings", { company: form, expected_revision: data.revision });
      if (result.data.company) setForm(result.data.company);
      await refresh();
      onSaved();
    } catch (err) { setError(getApiErrorMessage(err)); }
    finally { setBusy(false); }
  }
  return <form className="space-y-4" onSubmit={e => { e.preventDefault(); void save(); }}>
    <fieldset disabled={busy} className={panel + " min-w-0 space-y-4"}>
      <h2 className="text-lg font-semibold">Company information</h2>
      <div className="grid gap-4 sm:grid-cols-2">
        <label className="space-y-1 text-sm font-medium">Company name (English / default) *
          <input className={field} required maxLength={255} value={form.name} onChange={e => edit("name", e.target.value)}/></label>
        <label className="space-y-1 text-sm font-medium">Company name (Thai)
          <input className={field} maxLength={255} value={form.name_th ?? ""} onChange={e => edit("name_th", e.target.value)}/></label>
        <label className="space-y-1 text-sm font-medium sm:col-span-2">Address
          <textarea className={field} rows={3} maxLength={5000} value={form.address ?? ""} onChange={e => edit("address", e.target.value)}/></label>
        <label className="space-y-1 text-sm font-medium">Tax ID
          <input className={field} maxLength={20} value={form.tax_id ?? ""} onChange={e => edit("tax_id", e.target.value)}/></label>
        <label className="space-y-1 text-sm font-medium">Phone
          <input className={field} maxLength={50} value={form.phone ?? ""} onChange={e => edit("phone", e.target.value)}/></label>
        <label className="space-y-1 text-sm font-medium">Fax
          <input className={field} maxLength={50} value={form.fax ?? ""} onChange={e => edit("fax", e.target.value)}/></label>
      </div>
      <p className="text-xs text-slate-500">New documents use this information. Previously issued documents retain their saved company details.</p>
    </fieldset>
    <fieldset disabled={busy} className={panel + " min-w-0 space-y-4"}>
      <h2 className="text-lg font-semibold">Invoice printing</h2>
      <p className="text-sm text-slate-500">Select which copies to include when printing the saved copy set. Individual copies remain available.</p>
      <div className="space-y-3">
        {order.map(key => <div key={key} className="grid items-end gap-2 rounded-md border border-slate-200 p-3 sm:grid-cols-[1fr_2fr]">
          <label className="flex items-center gap-2 text-sm font-medium">
            <input type="checkbox" checked={print.enabled_copies.includes(key)}
              onChange={e => printEdit("enabled_copies", order.filter(k => k === key ? e.target.checked : print.enabled_copies.includes(k)))}/>
            {copyNames[key]} copy
          </label>
          <label className="space-y-1 text-sm">Printed title
            <input className={field} required maxLength={80} value={print[key]} onChange={e => printEdit(key, e.target.value)}/>
          </label>
        </div>)}
      </div>
      <div className="grid gap-3 sm:grid-cols-3">
        {([{ key: "receiver", title: "Receiver" }, { key: "delivery_person", title: "Delivery person" }, { key: "authorized", title: "Authorized signature" }] as const).map(({key, title}) =>
          <label key={key} className="space-y-1 text-sm font-medium">{title}
            <input className={field} required maxLength={80} value={print[key]} onChange={e => printEdit(key, e.target.value)}/>
          </label>)}
      </div>
      <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
        <p className="text-xs font-medium text-slate-600">Saved copy set preview · {print.enabled_copies.length} copies</p>
        <div className="mt-2 flex flex-wrap gap-2">{order.filter(k => print.enabled_copies.includes(k)).map(k =>
          <span key={k} className="rounded border border-slate-300 bg-white px-3 py-2 text-sm">{print[k]}</span>)}</div>
      </div>
      {!print.enabled_copies.length && <p role="alert" className="text-sm text-red-700">Select at least one copy.</p>}
      <p className="text-xs text-slate-500">These printing preferences are saved with new invoices. Previously issued invoices keep their saved preferences or original defaults.</p>
    </fieldset>
    {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
    <button className={primary} type="submit" disabled={busy || !form.name.trim() || !print.enabled_copies.length}>{busy ? "Saving…" : "Save company & invoice settings"}</button>
  </form>;
}
function LogoPanel({ exists, refresh }: { exists: boolean; refresh: () => Promise<unknown> }) {
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const query = useQuery({
    queryKey: ["company-settings-logo"], queryFn: async () => {
      const blob = (await api.get<Blob>("/company-settings/logo", { responseType: "blob" })).data;
      return new Promise<string>((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => typeof reader.result === "string" ? resolve(reader.result) : reject(new Error("Cannot read logo"));
        reader.onerror = reject; reader.readAsDataURL(blob);
      });
    },
    enabled: exists, staleTime: 0, retry: false,
  });
  const src = query.data;
  async function save(remove: boolean) {
    if (busy || (!remove && !file)) return;
    if (remove && !window.confirm("Remove the current company logo? New invoices will have no logo. Older documents without a saved logo may also change.")) return;
    if (!remove && file!.size > 5 * 1024 * 1024) { setError("Select an image up to 5 MB."); return; }
    setBusy(true); setError("");
    try {
      if (remove) {
        await api.delete("/company-settings/logo");
      } else {
        const data = await new Promise<string>((resolve, reject) => {
          const reader = new FileReader();
          reader.onload = () => typeof reader.result === "string" ? resolve(reader.result.split(",")[1] ?? "") : reject(new Error("Cannot read image"));
          reader.onerror = reject; reader.readAsDataURL(file!);
        });
        await api.put("/company-settings/logo", { data });
      }
      setFile(null); await refresh();
      if (!remove) void query.refetch();
    } catch (err) { setError(getApiErrorMessage(err)); }
    finally { setBusy(false); }
  }
  return <section className={panel + " space-y-3"}>
    <h2 className="text-lg font-semibold">Company logo</h2>
    <div className="flex flex-wrap items-center gap-4">
      <div className="flex h-24 w-40 items-center justify-center rounded border border-slate-200 bg-white p-2">
        {exists && src ? <img src={src} alt="Company logo" className="max-h-full max-w-full object-contain"/> : <span className="text-xs text-slate-500">{exists ? "Logo preview unavailable" : "No logo"}</span>}
      </div>
      <div className="min-w-0 flex-1 space-y-2">
        <label className="block text-sm font-medium">Choose PNG or JPEG
          <input type="file" accept="image/png,image/jpeg" className="mt-1 block max-w-full text-sm" disabled={busy} onChange={e => setFile(e.target.files?.[0] ?? null)}/>
        </label>
        <p className="text-xs text-slate-500">Up to 5 MB and 2000 × 2000 pixels. Saved as PNG.</p>
        <div className="flex flex-wrap gap-2">
          <button className={button} type="button" disabled={!file || busy} onClick={() => void save(false)}>Upload logo</button>
          <button className={button} type="button" disabled={!exists || busy} onClick={() => void save(true)}>Remove logo</button>
        </div>
      </div>
    </div>
    <p className="text-xs text-slate-500">New invoices preserve the logo present at issuance, including no logo. Invoices issued before Phase 11.2 and other document types continue to use their existing logo behavior.</p>
    {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
  </section>;
}
export default function CompanySettingsPage() {
  const [saved, setSaved] = useState(false);
  const query = useQuery({
    queryKey: ["company-settings"], queryFn: async () => (await api.get<Settings>("/company-settings")).data,
    retry: false, refetchOnWindowFocus: false, staleTime: 0,
  });
  return <div className="space-y-4">
    {query.isError ? <section className={panel}><p role="alert" className="text-sm text-red-700">{getApiErrorMessage(query.error)}</p><p className="mt-2 text-xs text-slate-600">Local settings require PTBIZ_ENABLE_LOCAL_SETTINGS=1 on the directly connected development backend. Do not enable this flag in cloud deployments.</p><button className={button + " mt-3"} onClick={() => void query.refetch()}>Retry</button></section>
      : !query.data ? <p className="text-sm text-slate-500">Loading settings…</p>
      : <>{saved && <p role="status" className="text-sm text-emerald-700">Company and document settings saved.</p>}<CompanyForm key={query.data.revision} data={query.data} refresh={query.refetch} onSaved={() => setSaved(true)}/><LogoPanel exists={query.data.logo_exists} refresh={query.refetch}/></>}
  </div>;
}
