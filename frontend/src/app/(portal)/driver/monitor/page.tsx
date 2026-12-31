"use client";
import { StatusBadge } from "@/components/shared/status-badge";
import { DRIVER_LABELS as labels, TRIP_LABELS } from "@/lib/operational-copy";
import { ContractFiles } from "../files";
import { usePathname } from "next/navigation";

import { useState, type FormEvent } from "react";
import Image from "next/image";
import { useQuery } from "@tanstack/react-query";
import { RefreshCw } from "lucide-react";
import { MonitoringClientFilter, type MonitoringClient } from "@/components/shared/monitoring-client-filter";
import { PageHeader } from "@/components/shared/page-header";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { api } from "@/lib/api/client";

type Named = {id:string; name:string; eligible?:boolean; contract?:string|null};
type Person = Named & {travel?:boolean;status:string; offices:Named[]; last_location:null|{latitude:number;longitude:number;at:string}};
type Order = {contract?:string|null; employee_id?:string;id:string;driver:string;office_id:string;destination:string;status:string;reason?:string};
type Issue = {id:string;driver:string;plate:string;destination:string;purpose:string;start_km:number;end_km:number|null;
  flags:string[];reason:string|null;ended_at:string|null;started_at:string;
  correction:null|{id:string;reason:string;proposed:{end_km?:number;destination?:string;purpose?:string}}};
type Extra = {id:string;driver:string;minutes:number;action:"verify"|"approve"|"cutoff_review";date:string;evidence?:string;check_in?:string;check_out?:string};
type Alert = {id:string;driver:string;category:string;note:string;plate:string|null;trip_id:string|null;
  status:string;triggered_at:string;location:null|{latitude:number;longitude:number;captured_at:string}};
type Data = {clients?:MonitoringClient[];other_sos_count?:number;outsourcing?:boolean;journeys?:{id:string;driver:string;plate:string;destination:string;purpose:string;instructed_by?:string;status:string;started_at:string}[];temporary?:{id:string;plate:string;model:string;driver:string}[];kinds?:string[];sos?:Alert[];drivers:Person[];orders:Order[];issues:Issue[];overtime:Extra[];as_of:string;pending_orders:number;
  contracts:{id:string;office_id:string;name:string}[]};

const time = (s:string) => new Date(s).toLocaleString("id-ID",{dateStyle:"medium",timeStyle:"short"});
const panel="rounded-xl border bg-card p-4 space-y-3";
const tabs=["Tim","Order","Pemeriksaan","Lembur"];

export default function Monitor(){
  const [client, setClient] = useState("");
  const path = usePathname();
  const [tab, setTab] = useState(path === "/driver/journeys" ? "Order" : "Tim");
  return <DriverMonitor key={client} client={client} setClient={setClient} tab={tab} setTab={setTab} />;
}

function DriverMonitor({ client, setClient, tab, setTab }: {
  client: string;
  setClient: (id: string) => void;
  tab: string;
  setTab: (label: string) => void;
}) {
  const [term,setTerm]=useState("");
  const [contract,setContract]=useState("");
  const [office,setOffice]=useState("");
  const [busy,setBusy]=useState(false);
  const [message,setMessage]=useState("");
  const [photo,setPhoto]=useState("");
  const query=useQuery({queryKey:["driver-monitor",client],queryFn:()=>api.get<Data>("driver/monitor", { params: { client_id: client || undefined } }),
    gcTime:0,refetchInterval:30000,retry:false});
  const data=query.data;
  async function run(path:string,body?:unknown,form?:HTMLFormElement){
    if(busy)return;
    setBusy(true);setMessage("");
    try{
      if(body){
        await api.post(path,body);
        form?.reset();
        await query.refetch();
        setMessage("Perubahan tersimpan.");
      }else setPhoto((await api.get<{photo:string}>(path)).photo);
    }catch(e){setMessage(e instanceof Error?e.message:"Permintaan gagal.");}
    finally{setBusy(false);}
  }
  if(query.isError||!data)return <div aria-busy={!query.isError} className={panel}>{query.isError?"Pengawasan tidak dapat dimuat.":"Memuat tim…"}
    {client && query.isError && <Button variant="outline" onClick={()=>setClient("")}>Semua klien</Button>}
    {query.isError&&<Button onClick={()=>query.refetch()}>Coba lagi</Button>}</div>;
  const states = data.outsourcing
    ? ["not_started", "standby", "working", "break", "completed"]
    : ["not_started", "standby", "driving", "waiting", "break", "completed"];
  const reassign = data.orders.filter((order) => order.status === "reassign").length;
  const offices=[...new Map(data.drivers.flatMap(d=>d.offices).map(o=>[o.id,o])).values()];
  const members=(id:string, key?:string|null, exclude?:string)=>data.drivers.filter(d=>d.id!==exclude&&d.offices.some(o=>o.id===id&&o.eligible!==false&&(o.contract??"")===(key??""))).map(d=><option value={d.id} key={d.id}>{d.name}</option>);
  const selected=offices.find(o=>o.id===office)?.id??offices[0]?.id;
  function create(e:FormEvent<HTMLFormElement>){
    e.preventDefault();
    const form=new FormData(e.currentTarget);
    void run("driver/orders",{office_id:selected,employee_id:form.get("employee"),contract_id:form.get("contract")||null,
      route:{destination:form.get("destination"),purpose:form.get("purpose"),passenger:form.get("passenger"),
        estimate_minutes:Number(form.get("estimate"))||null}},e.currentTarget);
  }
  return <main className="space-y-5">
    <PageHeader title="Monitoring Driver" description={`Diperbarui ${time(data.as_of)} · Waktu perangkat`}
      actions={<Button variant="outline" disabled={query.isFetching} onClick={()=>query.refetch()}><RefreshCw size={16}/> Perbarui</Button>}/>
    <div className="max-w-sm">
      <MonitoringClientFilter clients={data.clients} value={client} onChange={setClient} disabled={busy} />
    </div>
    {!!data.other_sos_count && <p role="alert" className="text-sm font-semibold text-red-800">
      Ada {data.other_sos_count} SOS aktif di luar filter ini.{" "}
      <button className="underline" onClick={() => setClient("")}>Lihat semua klien</button>
    </p>}
    {!!data.sos?.length && <h2 className="font-semibold text-red-800">SOS aktif ({data.sos.length})</h2>}
    {data.sos?.map(a=><section key={a.id} role="alert" className="space-y-2 rounded-xl border border-red-400 bg-red-50 p-4 text-red-950">
      <h2 className="font-semibold">SOS · {a.driver} · {labels[a.category]}</h2>
      <p>{time(a.triggered_at)} · {a.plate??"Tanpa kendaraan"} {a.note}</p>
      {a.trip_id&&<p className="break-all text-sm">Perjalanan {a.trip_id}</p>}
      <p>{a.location?`GPS ${a.location.latitude}, ${a.location.longitude} · ${time(a.location.captured_at)}`:"Lokasi belum tersedia"}</p>
      <Button disabled={busy} onClick={()=>run(`driver/sos/${a.id}/${a.status==="open"?"acknowledge":"resolve"}`,{})}>
        {a.status==="open"?"Tanggapi SOS":"Tandai selesai"}</Button>
    </section>)}
    <nav aria-label="Pengawasan" className={data.outsourcing ? "grid grid-cols-2 gap-3" : "grid grid-cols-2 gap-3 lg:grid-cols-4"}>
      {tabs.map((label,i)=>data.outsourcing && (i===1||i===2) ? null : <button key={label} aria-pressed={tab===label} onClick={()=>{setTab(label);setMessage("");}}
        className={`rounded-xl border p-4 text-left ${tab===label?"bg-primary text-primary-foreground":"bg-card"}`}>
        <span className="block text-2xl font-semibold">{[data.drivers.length,data.pending_orders,data.issues.length,data.overtime.length][i]}</span>
        {i === 1 ? "Order menunggu" : label}
        {i === 1 && <span className="block text-xs">Perjalanan · {reassign} perlu dialihkan</span>}</button>)}
    </nav>
    {message&&<p role="status">{message}</p>}
    {data.temporary?.map(v=><form key={v.id} className={panel} onSubmit={e=>{
      e.preventDefault();
      const kind=String(new FormData(e.currentTarget).get("kind"));
      void run("driver/temporary/"+v.id+"/approve?kind="+encodeURIComponent(kind),{});
    }}>
      <h2 className="font-semibold">Izin sementara · {v.plate}</h2>
      <p>{v.driver} meminta {v.model} sampai absen pulang.</p>
      <label>Jenis kendaraan<Select name="kind" required>{data.kinds?.map(k=><option key={k}>{k}</option>)}</Select></label>
      <Button disabled={busy||!data.kinds?.length}>Setujui untuk periode ini</Button>
    </form>)}
    {tab === "Tim" && (
      <dl aria-label="Status pengemudi" className="flex flex-wrap gap-x-6 gap-y-2 text-sm">
        {states.map((state) => (
          <div key={state} className="flex items-center gap-2">
            <dt className="text-muted-foreground">{state === "waiting" ? TRIP_LABELS.waiting : labels[state]}</dt>
            <dd className="font-semibold tabular-nums">{data.drivers.filter((d) => d.status === state).length}</dd>
          </div>
        ))}
      </dl>
    )}
    {data.outsourcing && <ContractFiles clientId={client}/>}
    {tab==="Tim"&&<>
      {!data.drivers.length && <p className="text-sm text-muted-foreground">Tidak ada pengemudi pada filter ini.</p>}
      <Input aria-label="Cari pengemudi" placeholder="Cari pengemudi" value={term} onChange={e=>setTerm(e.target.value)}/>
      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
      {data.drivers.filter(d=>d.name.toLowerCase().includes(term.trim().toLowerCase())).map(d=><article key={d.id} className={panel}>
        <h2 className="font-semibold">{d.name}</h2>
        <p className="text-sm">{d.offices.map(o=>o.name).join(", ")}</p>
        <StatusBadge value={d.status} labels={labels} />
        {d.travel && <p>Dinas luar kota</p>}
        {!data.outsourcing && <p className="text-sm text-muted-foreground">{d.last_location?
          `${d.last_location.latitude.toFixed(5)}, ${d.last_location.longitude.toFixed(5)} · ${time(d.last_location.at)}`:"Lokasi belum tercatat"}</p>}
      </article>)}</div>
      {!data.drivers.length&&<p>Tidak ada pengemudi dalam cakupan operasional Anda.</p>}
    </>}
    {!data.outsourcing&&tab==="Order"&&<>
      {selected&&<form className={panel} onSubmit={create}>
        <h2 className="font-semibold">Buat order</h2>
        <div className="grid gap-3 md:grid-cols-2">
          <label>Lokasi<Select value={selected} onChange={e=>{setOffice(e.target.value);setContract("");}}>{offices.map(o=><option key={o.id} value={o.id}>{o.name}</option>)}</Select></label>
          <label>Penempatan<Select name="contract" required={!!client} value={contract} onChange={e=>setContract(e.target.value)}><option value="">{client ? "Pilih kontrak" : "Internal"}</option>
            {data.contracts.filter(c=>c.office_id===selected).map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</Select></label>
          <label>Pengemudi<Select required name="employee" key={selected+contract}>{members(selected,contract)}</Select></label>
          <label>Tujuan<Input required name="destination" maxLength={250}/></label>
          <label>Keperluan<Input required name="purpose" maxLength={250}/></label>
          <label>Penumpang / PIC<Input name="passenger" maxLength={120}/></label>
          <label>Estimasi menit<Input name="estimate" type="number" min={1} max={10080}/></label>
        </div><Button disabled={busy}>Kirim order</Button>
      </form>}
      {!!data.journeys?.length&&<section className={panel}><h2 className="font-semibold">Perjalanan hari ini</h2>
        {data.journeys.map(t=><article key={t.id} className="border-t pt-3 text-sm">
          <strong>{t.driver} · {t.plate} · {t.destination}</strong>
          <p>{time(t.started_at)} · {TRIP_LABELS[t.status] ?? labels[t.status]} · {t.purpose}</p>
          {t.instructed_by&&<p>Pemberi instruksi · {t.instructed_by}</p>}
        </article>)}</section>}
      {data.orders.map(o=><form key={o.id} className={panel} onSubmit={e=>{e.preventDefault();
        void run(`driver/orders/${o.id}/assign`,{employee_id:new FormData(e.currentTarget).get("employee")});}}>
        <h2 className="font-semibold">{o.driver} · {o.destination}</h2><p>{labels[o.status]} {o.reason}</p>
        <label>Alihkan ke<Select required name="employee"><option value="">Pilih pengemudi</option>{members(o.office_id,o.contract,o.employee_id)}</Select></label>
        <Button disabled={busy}>Alihkan order</Button>
      </form>)}
    </>}
    {tab==="Pemeriksaan"&&<>
      {!data.issues.length&&<p>Tidak ada perjalanan yang perlu diperiksa.</p>}
      {data.issues.map(t=><form className={panel} key={t.correction?.id??t.id} onSubmit={e=>{
        e.preventDefault();const form=new FormData(e.currentTarget);
        void run(`driver/trips/${t.id}/review`,{action:form.get("action"),note:form.get("note"),correction_id:t.correction?.id??null});}}>
        <h2 className="font-semibold">{t.driver} · {t.plate} · {t.destination}</h2>
        <p>{t.purpose} · {time(t.started_at)} · {t.start_km} → {t.end_km??"—"} km</p>
        <p>{t.flags.map(f=>labels[f]??f).join(", ")} {t.reason}</p>
        {t.correction&&<div className="rounded-md bg-muted p-3">Usulan koreksi · {t.correction.reason}
          <p>{[t.correction.proposed.destination,t.correction.proposed.purpose,
            t.correction.proposed.end_km!=null?`${t.correction.proposed.end_km} km`:""].filter(Boolean).join(" · ")}</p></div>}
        <div className="flex flex-wrap gap-2">
          {["start",...(t.ended_at?["end"]:[])].map(k=><Button type="button" variant="outline" key={k} disabled={busy}
            onClick={()=>run(`driver/trips/${t.id}/evidence/${k}`)}>Foto {k==="start"?"awal":"akhir"}</Button>)}
          {t.correction&&<Button type="button" variant="outline" disabled={busy} onClick={()=>run(`driver/corrections/${t.correction?.id}/proof`)}>Bukti koreksi</Button>}
        </div>
        {t.ended_at?<><label>Keputusan<Select name="action" required><option value="">Pilih keputusan</option>
          <option value="approve">Setujui</option><option value="reject">Tolak</option></Select></label>
          <Input name="note" required maxLength={500} aria-label="Catatan pemeriksa" placeholder="Catatan pemeriksa"/>
          <Button disabled={busy}>Simpan keputusan {t.correction?"koreksi":"perjalanan"}</Button></>:<p>Menunggu perjalanan berakhir.</p>}
      </form>)}
    </>}
    {tab==="Lembur"&&<>
      {!data.overtime.length&&<p>Tidak ada pengajuan yang menunggu keputusan Anda.</p>}
      {data.overtime.map(o=><form key={o.id} className={panel} onSubmit={e=>{e.preventDefault();
        const fields = new FormData(e.currentTarget);
        void run(`reports/overtime/${o.id}`,{action:o.action,minutes:o.action==="approve"?Number(fields.get("minutes")):o.minutes,
          ...(o.action==="cutoff_review" && {reason:fields.get("reason")})});}}>
        <h2 className="font-semibold">{o.driver} · {o.date}</h2><p>{o.minutes} menit diajukan</p>
        {o.action==="cutoff_review"&&<>
          <p>PIC belum merespons. Alasan pengajuan · {o.evidence}</p>
          <p>{o.check_in && time(o.check_in)} – {o.check_out && time(o.check_out)}</p>
          <label>Bukti dan hasil tinjauan HR<Input required name="reason" maxLength={500}/></label>
        </>}
        {o.action==="approve"&&<label>Menit disetujui<Input required name="minutes" type="number" min={1} max={o.minutes} defaultValue={o.minutes}/></label>}
        <div className="flex flex-wrap gap-2"><Button disabled={busy}>{o.action==="cutoff_review"?"Teruskan ke supervisor":o.action==="verify"?"Verifikasi untuk HR":"Setujui untuk penggajian"}</Button>
        {o.action!=="cutoff_review"&&<Button type="button" variant="outline" disabled={busy} onClick={()=>run(`reports/overtime/${o.id}`,{action:"reject",minutes:0})}>Tolak</Button>}</div>
      </form>)}
    </>}
    <Dialog open={!!photo} onOpenChange={()=>setPhoto("")}><DialogContent>
      <DialogTitle>Bukti perjalanan</DialogTitle><DialogDescription>Dokumen terbatas untuk pemeriksaan.</DialogDescription>
      {photo&&<Image src={photo} unoptimized alt="Bukti perjalanan" width={600} height={450} className="max-h-[65vh] object-contain"/>}
    </DialogContent></Dialog>
  </main>;
}
