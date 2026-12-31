import { stepUp } from "@/lib/auth/passkeys";
import { DRIVER_FILE_LABELS as labels } from "@/lib/operational-copy";
import { useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, apiDownload } from "@/lib/api/client";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";

type Driver = {employee_id:string; contract_id:string; name:string; site:string};
type FileRow = {
  id:string; state:string; kind:string; contract:string; actions:string[]; note:string; version:number;
  data:{start:string; end:string; name:string; note:string; urgent:boolean; scores?:number[];
    pending_days?:Record<string,string>;replaces?:string;scheduled:number; present:number; unresolved:number; rows:(string|number)[][]; work:number; overtime:number; estimate?:number};
};
type Listing = {enabled_kinds:string[]; role:string; today:string; contracts:{id:string;name:string;cutoff:number}[]; files:FileRow[]};

const aspects = ["Kedisiplinan","Kesopanan","Kerapian","Kemampuan mengemudi","Kepatuhan instruksi","Kerahasiaan"];

export function ContractFiles({drivers, clientId}: {drivers?:Driver[]; clientId?:string}) {
  const query = useQuery({queryKey:["driver-files",!!drivers,clientId],queryFn:()=>api.get<Listing>("driver/files", { params: { client_id: clientId || undefined } }),
    gcTime:0,retry:false,refetchInterval:60000});
  const [preferredKind,setKind]=useState("complaint");
  const [busy,setBusy]=useState(false);
  const [message,setMessage]=useState("");
  const data=query.data;
  if (!data || query.error) return <p role="status" aria-busy={!query.error}>{query.error?.message ?? "Memuat rekap kontrak…"}</p>;
  const enabled=data.enabled_kinds ?? [];
  const kinds=["complaint","replacement","schedule","rating"].filter(k=>enabled.includes(k));
  const kind=kinds.includes(preferredKind)?preferredKind:kinds[0];
  const files=data.files.filter(f=>enabled.includes(f.kind));
  if (!enabled.length) return null;
  async function send(path:string, body:unknown, form?:HTMLFormElement){
    if (busy) return;
    setBusy(true);setMessage("");
    try {
      await api.post("driver/files/"+path,body);
      form?.reset();
      await query.refetch();
      setMessage("Perubahan tercatat.");
    } catch(e){setMessage(e instanceof Error?e.message:"Perubahan gagal.");}
    finally{setBusy(false);}
  }
  function request(event:FormEvent<HTMLFormElement>){
    event.preventDefault();
    const form=new FormData(event.currentTarget);
    const [contract,employee]=String(form.get("driver")).split("/");
    void send("requests",{contract,employee,kind,note:form.get("note"),urgent:form.has("urgent"),
      scores:kind==="rating"?form.getAll("score").map(Number):null},event.currentTarget);
  }
  return <section className="space-y-4 rounded-xl border bg-card p-4 text-sm">
    <h2 className="text-base font-semibold">Timesheet dan permintaan klien</h2>
    {enabled.includes("timesheet") && data.role==="hr" && data.contracts.length > 0 && <form className="flex flex-wrap items-end gap-3" onSubmit={event=>{
      event.preventDefault();void send("timesheet",Object.fromEntries(new FormData(event.currentTarget)));
    }}>
      <label>Kontrak<Select name="contract" required>{data.contracts.map(c=><option key={c.id} value={c.id}>{c.name} · cutoff {c.cutoff}</option>)}</Select></label>
      <label>Akhir periode<Input name="end" type="date" required max={data.today}/></label>
      <Button disabled={busy}>Buat draf timesheet</Button>
    </form>}
    {kinds.length>0 && drivers && drivers.length>0 && ["main","operations"].includes(data.role) &&
      <form className="grid gap-3 sm:grid-cols-2" onSubmit={request}>
        <label>Driver<Select name="driver" required>{drivers.map(d=><option key={d.contract_id+d.employee_id} value={d.contract_id+"/"+d.employee_id}>{d.name} · {d.site}</option>)}</Select></label>
        <label>Jenis<Select value={kind} onChange={e=>setKind(e.target.value)}>{kinds.map(k=><option key={k} value={k}>{labels[k]}</option>)}</Select></label>
        {kind==="rating" && aspects.map(label=><label key={label}>{label} (1–5)<Input type="number" name="score" min={1} max={5} required/></label>)}
        <label>Catatan untuk tim operasional<Input required name="note" minLength={3} maxLength={500}/></label>
        <label className="self-end py-2"><input name="urgent" type="checkbox"/> Mendesak</label>
        <Button disabled={busy}>Kirim ke supervisor</Button>
      </form>}
    {message && <p role="status">{message}</p>}
    {!files.length && <p>Belum ada dokumen dalam cakupan Anda.</p>}
    {files.map(f=><details className="border-t pt-3" key={f.id+f.version}>
      <summary className="cursor-pointer font-medium">
        {f.data.urgent && "Mendesak · "}{labels[f.kind]} · {data.contracts.find(c=>c.id===f.contract)?.name} · {f.data.name ?? f.data.end} · {labels[f.state]}
      </summary>
      <div className="mt-3 space-y-3">
        <p className="text-muted-foreground">Referensi {f.id} · Versi {f.version}</p>
        {f.kind==="bko" && <p>{new Date(f.data.start).toLocaleString("id-ID")} – {new Date(f.data.end).toLocaleString("id-ID")}</p>}
        {f.data.note && <p>{f.data.note}</p>}
        {f.data.scores?.map((score,index)=><p key={index}>{aspects[index]} · {score}/5</p>)}
        {f.note && <p>Catatan pemeriksa · {f.note}</p>}
        {f.kind==="timesheet" && <>
          {f.data.replaces && <p>Koreksi atas {f.data.replaces}</p>}
          {f.actions.includes("absence") && Object.entries(f.data.pending_days ?? {}).map(([key,person])=>
            <Button key={key} disabled={busy} variant="outline" onClick={()=>{
              if(!window.confirm("Pastikan seluruh bukti luring tersinkron, izin diperiksa dan ketidakhadiran dikonfirmasi untuk "+person))return;
              const note=window.prompt("Alasan penetapan alpa terverifikasi");
              if(note)void send(f.id+"/decision",{action:"absence",note,version:f.version,missing_key:key,sync_checked:true});
            }}>Verifikasi alpa · {person} · {key.slice(0,8)}</Button>)}
          <p>{f.data.start} – {f.data.end} · Kerja {f.data.work} menit · Lembur disetujui {f.data.overtime} menit</p>
          <p>Jadwal roster dan shift {f.data.scheduled} hari-orang · Hadir {f.data.present} hari-orang · Belum terverifikasi {f.data.unresolved}</p>
          {f.data.estimate != null && <p>Estimasi jasa {f.data.estimate.toLocaleString("id-ID",{style:"currency",currency:"IDR"})}</p>}
          <div className="overflow-auto"><table className="w-full text-left [&_td]:p-2 [&_th]:p-2">
            <thead><tr>{["Tanggal","Driver","Masuk","Pulang","Kerja (mnt)","Jeda (mnt)","Lembur (mnt)","Dinas","Status","BKO",...(f.data.rows[0]?.length>10?["Jadwal","Koreksi"]:[])].map(k=><th key={k}>{k}</th>)}</tr></thead>
            <tbody>{f.data.rows.map((row,i)=><tr key={i}>{row.map((v,j)=><td key={j}>{v}</td>)}</tr>)}</tbody>
          </table></div>
          {["locked","superseded"].includes(f.state) && ["xlsx","pdf"].map(fmt=><Button key={fmt} variant="outline" onClick={()=>void (!["hr", "supervisor"].includes(data.role) ? stepUp(true) : Promise.resolve()).then(()=>apiDownload("driver/files/"+f.id+"/export",{fmt},"timesheet-"+f.data.end+"."+fmt)).catch(()=>setMessage("Ekspor gagal."))}>{fmt.toUpperCase()}</Button>)}
        </>}
        {f.actions.filter(a=>a!=="absence").map(action=><Button key={action} disabled={busy} className="mr-2" variant={action==="return"?"outline":"default"} onClick={()=>{
          const note=["return","review","close","correct","cancel"].includes(action)?window.prompt(action==="close"?"Hasil yang dapat dibagikan kepada klien":"Alasan atau hasil pemeriksaan"): "";
          if(note===null || (action==="confirm" && !window.confirm("Konfirmasi dan kunci timesheet ini?")))return;
          void send(f.id+"/decision",{action,note,version:f.version});
        }}>{labels[action]}</Button>)}
      </div>
    </details>)}
  </section>;
}
