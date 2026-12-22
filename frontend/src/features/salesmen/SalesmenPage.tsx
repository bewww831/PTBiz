import { useState } from "react";
import type { FormEvent } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import PageHeader from "@/components/shared/PageHeader";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { useDebounce } from "@/hooks/useDebounce";
import { getApiErrorMessage } from "@/utils/apiError";
import api from "@/services/api";

interface RecordData { id: string; code: string; name: string; is_active: boolean; commission_rate: string;
  nickname: string | null;
  region: string | null;
  phone: string | null;
  email: string | null;
  notes: string | null;
 }
const fields = [{"key": "nickname", "label": "Nickname", "max": 100}, {"key": "region", "label": "Region", "max": 150}, {"key": "phone", "label": "Phone", "max": 50}, {"key": "email", "label": "Email", "max": 255}, {"key": "notes", "label": "Notes", "max": 5000}] as const;
const inputClass = "w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900";
function Editor({ record, close }: { record?: RecordData; close: () => void }) {
  const qc = useQueryClient();
  const [code,setCode] = useState(record?.code ?? "");
  const [name,setName] = useState(record?.name ?? "");
  const [value,setValue] = useState(String(record?.commission_rate ?? 0));
  const [active,setActive] = useState(record?.is_active ?? true);
  const [extra,setExtra] = useState<Record<string,string>>(() => Object.fromEntries(fields.map(f => [f.key,record?.[f.key] ?? ""])));
  const [error,setError] = useState("");
  const mutation = useMutation({ mutationFn: async () => {
    const payload = { code:code.trim().toUpperCase(), name:name.trim(), commission_rate:value, ...Object.fromEntries(fields.map(f => [f.key,extra[f.key]?.trim() || null])) };
    if (record) await api.patch(`/salesmen/${record.id}`, {...payload,is_active:active});
    else await api.post("/salesmen",payload);
  }, onSuccess: async () => { await qc.invalidateQueries({queryKey:["salesmen"]}); close(); }, onError: e => setError(getApiErrorMessage(e)) });
  function submit(e:FormEvent<HTMLFormElement>) { e.preventDefault(); setError(""); if (!code.trim() || !name.trim() || !( /^\d{1,3}(\.\d{1,4})?$/.test(value) && Number(value) <= 100)) {setError("Enter a valid code, name and commission rate (%).");return;} mutation.mutate(); }
  return <form onSubmit={submit} className="space-y-4">
    <div className="grid gap-3 sm:grid-cols-2">
      <label className="space-y-1 text-sm">Code *<Input required maxLength={50} value={code} onChange={e=>setCode(e.target.value)} /></label>
      <label className="space-y-1 text-sm">Name *<Input required maxLength={255} value={name} onChange={e=>setName(e.target.value)} /></label>
      {fields.map(f=><label key={f.key} className={`space-y-1 text-sm ${f.max===5000?"sm:col-span-2":""}`}>{f.label}{f.max===5000?<textarea className={inputClass} rows={3} maxLength={f.max} value={extra[f.key]} onChange={e=>setExtra(old=>({...old,[f.key]:e.target.value}))}/>:<Input maxLength={f.max} value={extra[f.key]} onChange={e=>setExtra(old=>({...old,[f.key]:e.target.value}))}/>}</label>)}
      <label className="space-y-1 text-sm">Commission rate (%)<Input inputMode="decimal" required value={value} onChange={e=>setValue(e.target.value)}/></label>
      {record && <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={active} onChange={e=>setActive(e.target.checked)}/> Active record</label>}
    </div>
    {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
    <div className="flex justify-end gap-2"><Button type="button" variant="outline" disabled={mutation.isPending} onClick={close}>Cancel</Button><Button disabled={mutation.isPending} type="submit">{mutation.isPending?"Saving...":"Save salesman"}</Button></div>
  </form>;
}
export default function SalesmenPage() {
  const [search,setSearch]=useState(""); const term=useDebounce(search,300);
  const [all,setAll]=useState(false); const [page,setPage]=useState(0);
  const [open,setOpen]=useState(false); const [selected,setSelected]=useState<RecordData>();
  const query=useQuery({queryKey:["salesmen",term,all,page],queryFn:async()=> (await api.get<RecordData[]>("/salesmen",{params:{search:term,include_inactive:all,skip:page*25,limit:26}})).data});
  const rows=query.data?.slice(0,25) ?? [];
  return <div className="space-y-5">
    <PageHeader title="Salesmen" description="Manage salesmen and their business information." actions={<Button onClick={()=>{setSelected(undefined);setOpen(true);}}>Add Salesman</Button>}/>
    <div className="rounded-lg border bg-white p-4 text-slate-900 space-y-4">
      <div className="flex flex-wrap gap-3"><Input className="max-w-sm" placeholder="Search code, name or phone" maxLength={255} value={search} onChange={e=>{setSearch(e.target.value);setPage(0);}}/><select className="rounded border bg-white px-3 text-sm" value={all?"all":"active"} onChange={e=>{setAll(e.target.value==="all");setPage(0);}}><option value="active">Active only</option><option value="all">All records</option></select><Button variant="outline" onClick={()=>void query.refetch()}>Refresh</Button></div>
      {query.isError?<p role="alert" className="text-red-700">{getApiErrorMessage(query.error)}</p>:query.isPending?<p>Loading...</p>:<div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead className="border-b bg-slate-50"><tr>{["Code","Name","Region","Commission rate (%)","Status","Actions"].map(h=><th key={h} className="p-3">{h}</th>)}</tr></thead><tbody>{rows.map(row=><tr key={row.id} className="border-b"><td className="p-3">{row.code}</td><td className="p-3">{row.name}</td><td className="p-3">{row.region || "—"}</td><td className="p-3">{`${Number(row.commission_rate)}%`}</td><td className="p-3">{row.is_active?"Active":"Inactive"}</td><td className="p-3"><Button variant="outline" size="sm" onClick={()=>{setSelected(row);setOpen(true);}}>Edit</Button></td></tr>)}{!rows.length && <tr><td colSpan={6} className="p-6 text-center">No records found.</td></tr>}</tbody></table></div>}
      <div className="flex items-center justify-between"><span className="text-sm">Page {page+1}</span><div className="flex gap-2"><Button variant="outline" disabled={page===0} onClick={()=>setPage(p=>p-1)}>Previous</Button><Button variant="outline" disabled={(query.data?.length??0)<=25} onClick={()=>setPage(p=>p+1)}>Next</Button></div></div>
    </div>
    <Dialog open={open} onOpenChange={setOpen}><DialogContent className="max-h-[90dvh] w-[95vw] overflow-y-auto bg-white text-slate-900 sm:max-w-2xl"><DialogHeader><DialogTitle>{selected?"Edit":"Add"} Salesman</DialogTitle><DialogDescription>Manage salesman information.</DialogDescription></DialogHeader>{open && <Editor key={selected?.id??"new"} record={selected} close={()=>setOpen(false)}/>}</DialogContent></Dialog>
  </div>;
}
