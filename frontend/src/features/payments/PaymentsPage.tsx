import { useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useDebounce } from "@/hooks/useDebounce";
import { cancelPayment, createPayment, getPayment, getPayments, getReceivable } from "@/services/payment.service";
import type { PaymentCreate, PaymentStatus } from "@/types/payment";
import { dateLabel, definitelyRejected, money } from "@/features/returns/returnUtils";
import { getApiErrorMessage } from "@/utils/apiError";
import PaymentCreateForm from "./PaymentCreateForm";
import PaymentPdfActions from "./PaymentPdfActions";

const panel = "rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5";
const primary = "bg-[#163653] text-white hover:bg-[#20496D]";
const SIZE = 25;
const STORAGE = "ptbiz-pending-payment";
function readPending(): PaymentCreate | null {
  try {
    const raw = sessionStorage.getItem(STORAGE);
    if (!raw) return null;
    const value = JSON.parse(raw) as PaymentCreate;
    return value.request_id && value.customer_id && Array.isArray(value.allocations) ? value : null;
  } catch { return null; }
}
function savePending(value: PaymentCreate | null) {
  try { if (value) sessionStorage.setItem(STORAGE, JSON.stringify(value)); else sessionStorage.removeItem(STORAGE); }
  catch { /* In-memory confirmation lock still protects this page. */ }
}
function Status({ status }: { status: PaymentStatus }) {
  return <span className={`rounded-full px-2.5 py-1 text-xs font-medium ${status === "issued" ? "bg-emerald-50 text-emerald-800" : "bg-red-50 text-red-800"}`}>{status === "issued" ? "Issued" : "Cancelled"}</span>;
}

function PaymentList({ filter, view, clear, create }: {filter:string;view:(id:string)=>void;clear:()=>void;create:()=>void}) {
  const [search,setSearch] = useState("");
  const term=useDebounce(search,300);
  const [status,setStatus]=useState<PaymentStatus|"">("");
  const [page,setPage]=useState(0);
  const [from,setFrom]=useState("");
  const [to,setTo]=useState("");
  const dateValid=!from||!to||from<=to;
  const list=useQuery({queryKey:["payments","list",filter,term,status,from,to,page],queryFn:()=>getPayments({invoice_id:filter||undefined,search:term||undefined,status:status||undefined,date_from:from||undefined,date_to:to||undefined,skip:page*SIZE,limit:SIZE+1}),enabled:dateValid&&term===search});
  const rows=list.data?.slice(0,SIZE)??[];
  return <div className="space-y-4"><header className="flex flex-wrap items-center justify-between gap-3"><div><h1 className="text-2xl font-semibold text-[#163653]">Payments</h1><p className="text-sm text-slate-600">รับชำระเงิน</p></div><Button className={primary} onClick={create}>Record payment</Button></header>
    <section className={panel}>
      {filter&&<div className="mb-3 flex justify-between rounded-md bg-blue-50 p-2 text-sm"><span>Payments associated with selected invoice</span><Button size="sm" variant="outline" onClick={clear}>Show all</Button></div>}
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4"><label className="space-y-1 text-sm">Search<Input placeholder="Payment, reference or customer" maxLength={255} value={search} onChange={e=>{setSearch(e.target.value);setPage(0);}}/></label><label className="space-y-1 text-sm">Status<select className="min-h-9 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm" value={status} onChange={e=>{setStatus(e.target.value as PaymentStatus|"");setPage(0);}}><option value="">All statuses</option><option value="issued">Issued</option><option value="cancelled">Cancelled</option></select></label><label className="space-y-1 text-sm">From date<Input type="date" value={from} onChange={e=>{setFrom(e.target.value);setPage(0);}}/></label><label className="space-y-1 text-sm">To date<Input type="date" value={to} onChange={e=>{setTo(e.target.value);setPage(0);}}/></label></div>
      {!dateValid?<p className="mt-4 text-sm text-red-700">Invalid date range.</p>:term!==search||list.isPending?<p className="py-6 text-sm text-slate-500">Loading payments...</p>:list.isError?<p role="alert" className="mt-3 text-red-700">{getApiErrorMessage(list.error)}</p>:<><div className="mt-4 overflow-x-auto"><table className="w-full min-w-[800px] text-left text-sm"><thead className="bg-slate-50 text-xs text-slate-600"><tr><th className="p-3">Payment no.</th><th className="p-3">Customer</th><th className="p-3">Date</th><th className="p-3">Method</th><th className="p-3 text-right">Total (฿)</th><th className="p-3">Status</th><th className="p-3">Action</th></tr></thead><tbody>{rows.map(r=><tr key={r.id} className="border-b border-slate-100"><td className="p-3 font-medium text-[#163653]">{r.payment_number}</td><td className="p-3">{r.customer_snapshot.name}</td><td className="p-3">{dateLabel(r.payment_date)}</td><td className="p-3">{r.payment_method.replaceAll("_"," ")}</td><td className="p-3 text-right font-medium">{money(r.total_amount)}</td><td className="p-3"><Status status={r.status}/></td><td className="p-3"><Button variant="outline" size="sm" onClick={()=>view(r.id)}>View</Button></td></tr>)}{rows.length===0&&<tr><td colSpan={7} className="p-8 text-center text-slate-500">No payments found.</td></tr>}</tbody></table></div><div className="mt-4 flex justify-between"><p className="text-sm">Page {page+1}</p><div className="flex gap-2"><Button variant="outline" disabled={page===0||list.isFetching} onClick={()=>setPage(p=>p-1)}>Previous</Button><Button variant="outline" disabled={(list.data?.length??0)<=SIZE||list.isFetching} onClick={()=>setPage(p=>p+1)}>Next</Button></div></div></>}
    </section></div>;
}
async function refreshFinancial(qc: ReturnType<typeof useQueryClient>) {
  await Promise.all(["payments","receivables","sales-returns","invoices"].map(key=>qc.invalidateQueries({queryKey:[key]})));
}
function PaymentDetail({id,back}:{id:string;back:()=>void}) {
  const qc=useQueryClient();
  const lock=useRef(false);
  const [reason,setReason]=useState("");
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const query=useQuery({queryKey:["payments","detail",id],queryFn:()=>getPayment(id)});
  const r=query.data;
  async function cancel(){
    if(!r||r.status!=="issued"||!reason.trim()||lock.current||!window.confirm("Cancel this payment and restore its allocated balances?"))return;
    lock.current=true;setBusy(true);setError("");
    try{const result=await cancelPayment(id,reason.trim());qc.setQueryData(["payments","detail",id],result);await refreshFinancial(qc);}
    catch(err){setError(getApiErrorMessage(err));void query.refetch();}
    finally{lock.current=false;setBusy(false);}
  }
  return <div className="space-y-4"><Button variant="outline" disabled={busy} onClick={back}>Back to payments</Button>{query.isError?<p role="alert" className={panel}>{getApiErrorMessage(query.error)}</p>:!r?<p className={panel}>Loading payment...</p>:<>
    <section className={panel}><div className="flex flex-wrap justify-between gap-2"><div><h1 className="text-xl font-semibold text-[#163653]">{r.payment_number} <Status status={r.status}/></h1><p className="text-sm">{r.customer_snapshot.name}</p></div><div className="text-right"><p className="text-xs text-slate-500">{r.status==="cancelled"?"Cancelled amount":"Received amount"}</p><strong className="text-2xl text-[#163653]">฿{money(r.total_amount)}</strong></div></div><dl className="mt-4 grid gap-3 text-sm sm:grid-cols-3"><div><dt className="text-xs text-slate-500">Payment date</dt><dd>{dateLabel(r.payment_date)}</dd></div><div><dt className="text-xs text-slate-500">Method</dt><dd>{r.payment_method.replaceAll("_"," ")}</dd></div><div><dt className="text-xs text-slate-500">Reference</dt><dd>{r.reference || "—"}</dd></div><div className="sm:col-span-3"><dt className="text-xs text-slate-500">Notes</dt><dd className="whitespace-pre-wrap break-words">{r.notes || "—"}</dd></div></dl>{r.status==="cancelled"&&<p className="mt-3 rounded bg-red-50 p-3 text-sm text-red-800">Cancelled: {r.cancellation_reason}</p>}</section>
    <section className={panel}><h2 className="font-semibold text-[#163653]">Invoice allocations</h2><div className="mt-3 overflow-x-auto"><table className="w-full min-w-[420px] text-left text-sm"><thead className="bg-slate-50"><tr><th className="p-3">Invoice</th><th className="p-3">Invoice date</th><th className="p-3 text-right">Allocated (฿)</th></tr></thead><tbody>{r.allocations.map(a=><tr className="border-b" key={a.id}><td className="p-3">{a.invoice_number}</td><td className="p-3">{dateLabel(a.invoice_date)}</td><td className="p-3 text-right">{money(a.amount)}</td></tr>)}</tbody></table></div></section>
    <PaymentPdfActions key={r.id} paymentId={r.id} paymentNumber={r.payment_number}/>
    {r.status==="issued"&&<section className={panel}><h2 className="font-semibold text-red-800">Cancel payment</h2><p className="mt-2 text-sm text-slate-600">Cancellation restores the outstanding amounts without deleting the payment.</p><label className="mt-3 block space-y-1 text-sm">Reason<Input maxLength={1000} disabled={busy} value={reason} onChange={e=>setReason(e.target.value)}/></label><Button className="mt-3 border-red-300 text-red-800" variant="outline" disabled={busy||!reason.trim()} onClick={()=>void cancel()}>{busy?"Cancelling...":"Cancel payment"}</Button></section>}
    {error&&<p role="alert" className="text-sm text-red-700">{error}</p>}
  </>}</div>;
}

function FormLoader({customerId,invoiceId,back,confirm}:{customerId:string;invoiceId:string;back:()=>void;confirm:(data:PaymentCreate)=>void}) {
  const seed=useQuery({queryKey:["receivables","detail",invoiceId],queryFn:()=>getReceivable(invoiceId)});
  if(seed.isError)return <section className={panel}><p role="alert">{getApiErrorMessage(seed.error)}</p><Button variant="outline" onClick={back}>Back</Button></section>;
  if(!seed.data)return <p className={panel}>Loading invoice...</p>;
  if(seed.data.customer_id!==customerId||!["unpaid","partially_paid"].includes(seed.data.payment_status))return <section className={panel}><p>Invoice is no longer eligible for payment.</p><Button variant="outline" onClick={back}>Back</Button></section>;
  return <PaymentCreateForm key={invoiceId} customerId={customerId} seed={seed.data} onBack={back} onConfirm={confirm}/>;
}
export default function PaymentsPage(){
  const [params,setParams]=useSearchParams();
  const navigate=useNavigate();
  const qc=useQueryClient();
  const lock=useRef(false);
  const [pending,setPending]=useState<PaymentCreate|null>(readPending);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  async function submit(data:PaymentCreate){
    if(lock.current)return;
    lock.current=true;setBusy(true);setError("");setPending(data);savePending(data);
    try{
      const result=await createPayment(data);
      savePending(null);setPending(null);setParams({paymentId:result.id});
      await refreshFinancial(qc);
    }catch(err){
      setError(getApiErrorMessage(err));
      if(definitelyRejected(err)){savePending(null);setPending(null);await refreshFinancial(qc);}
    }finally{lock.current=false;setBusy(false);}
  }
  const id=params.get("paymentId");
  const customer=params.get("customerId");
  const invoice=params.get("invoiceId");
  const filter=params.get("invoiceFilter")??"";
  const back=()=>setParams(filter?{invoiceFilter:filter}:{});
  if(pending)return <section className={panel}><h1 className="font-semibold text-[#163653]">Payment confirmation · ฿{money(pending.total_amount)}</h1><p className="my-3 text-sm text-slate-600">{busy?"Submitting payment...":"The previous request did not return a confirmed result. Retry the same request ID; do not create a second payment for this receipt."}</p>{error&&<p role="alert" className="my-2 text-red-700">{error}</p>}<Button disabled={busy} onClick={()=>void submit(pending)}>{busy?"Confirming...":"Retry same confirmation"}</Button></section>;
  return <div className="space-y-4">{error&&<p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-800">{error}</p>}{id?<PaymentDetail key={id} id={id} back={back}/>:customer&&invoice?<FormLoader key={invoice} customerId={customer} invoiceId={invoice} back={()=>navigate("/receivables")} confirm={data=>void submit(data)}/>:<PaymentList key={filter} filter={filter} view={id=>setParams({paymentId:id,...(filter?{invoiceFilter:filter}:{})})} clear={()=>setParams({})} create={()=>navigate("/receivables")}/>}</div>;
}
