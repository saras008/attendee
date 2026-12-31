"use client";

import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import { stepUp } from "@/lib/auth/passkeys";
import { Button } from "@/components/ui/button";

const path = "/support/tickets";
const categories: Record<string,string> = {
  access:"Akses akun", attendance:"Kendala absensi", schedule:"Jadwal",
  sync:"Sinkronisasi", device:"Perangkat", other:"Lainnya",
};
const states: Record<string,string> = {
  new:"Baru", assigned:"Ditugaskan", processing:"Diproses", waiting:"Menunggu petugas",
  resolved:"Selesai", reopened:"Dibuka kembali",
};
const priorities: Record<string,string> = {normal:"Normal",high:"Tinggi",low:"Rendah"};
type Ticket = {
  id:string; number:string; category:string; status:string; priority:string; revision:number;
  reporter:string; owner:string|null; app_version:string|null; updated_at:string; resolved_at:string|null;
  next:string[]; can_reply:boolean;
};
type Detail = Ticket & {history:{
  revision:number; message:string; sender:string; status:string; created_at:string; priority:string;
}[]};
const date = (s:string) => new Date(s).toLocaleString("id-ID");
const input = "block w-full rounded-md border bg-background p-2 mt-1";

export function SupportDesk({actor}:{actor:string}) {
  const [queue,setQueue] = useState(false);
  const access = useQuery({
    queryKey:["support-access",actor], gcTime:0, retry:false,
    queryFn:()=>api.get<{queue:boolean}>(path+"/access"),
  });
  const handling = !!access.data?.queue && !access.isError && queue;
  return <main className="space-y-4">
    <h1 className="text-2xl font-semibold">Pusat Bantuan</h1>
    <p className="text-sm">Untuk masalah aplikasi. Gunakan menu SOS untuk keadaan darurat atau ajukan koreksi melalui absensi.</p>
    {access.data?.queue && !access.isError && <div className="flex gap-2">
      <Button variant={handling?"outline":"default"} onClick={()=>setQueue(false)}>Laporan saya</Button>
      <Button variant={handling?"default":"outline"} onClick={()=>setQueue(true)}>Antrean penanganan</Button>
    </div>}
    <Inbox key={String(handling)} actor={actor} queue={handling}/>
  </main>;
}

function Inbox({actor,queue}:{actor:string;queue:boolean}) {
  const [offset,page] = useState(0);
  const [id,select] = useState("");
  const cache = useQueryClient();
  const key = ["support",actor,queue];
  const list = useQuery({
    queryKey:[...key,"list",offset], gcTime:0, retry:false,
    queryFn:({signal})=>api.get<Ticket[]>(path,{params:{queue,offset},signal}),
  });
  const detail = useQuery({
    queryKey:[...key,"detail",id], enabled:!!id, retry:false, gcTime:0,
    queryFn:({signal})=>api.get<Detail>(path+"/"+id,{params:{queue},signal}),
  });
  function refresh() { void cache.invalidateQueries({queryKey:key}); }
  function jump(n:number) { page(n); select(""); }
  function sent(ticket:Ticket) { page(0); select(ticket.id); refresh(); }
  if (list.isError) return <p role="alert">Daftar tidak tersedia. <Button onClick={refresh}>Coba lagi</Button></p>;
  return <div className="grid gap-5 lg:grid-cols-[minmax(16rem,1fr)_2fr]">
    <aside className="space-y-2">
      <div className="flex flex-wrap gap-2">
        {!queue && <Button onClick={()=>select("")}>Buat laporan</Button>}
        <Button variant="outline" onClick={refresh}>Perbarui</Button>
      </div>
      {list.isPending && <p>Memuat laporan…</p>}
      {list.data?.length===0 && <p>Belum ada laporan.</p>}
      {list.data?.map(t=><button key={t.id} aria-pressed={id===t.id} onClick={()=>select(t.id)}
        className="block w-full rounded-lg border p-3 text-left text-sm aria-pressed:border-primary aria-pressed:bg-muted">
        <strong>{categories[t.category]} · {states[t.status]}</strong>
        <span className="block break-all text-xs">{t.number}</span>
        <span>{priorities[t.priority]} · {date(t.updated_at)}</span>
      </button>)}
      <div className="flex gap-2">
        {offset>0 && <Button variant="outline" onClick={()=>jump(offset-50)}>Sebelumnya</Button>}
        {list.data?.length===50 && <Button variant="outline" onClick={()=>jump(offset+50)}>Berikutnya</Button>}
      </div>
    </aside>
    <section className="min-w-0 space-y-4 rounded-xl border p-4 text-sm">
      {!id ? queue ? <p>Pilih laporan untuk melihat percakapan.</p> : <Compose queue={false} sent={sent}/> :
        detail.isError ? <p role="alert">Laporan tidak tersedia. Periksa akses dan perbarui daftar.</p> :
        !detail.data ? <p>Memuat riwayat…</p> : <>
          <History item={detail.data}/>
          <Compose key={id+":"+detail.data.revision} queue={queue} item={detail.data} sent={sent}/>
        </>}
    </section>
  </div>;
}

function History({item}:{item:Detail}) {
  return <>
    <h2 className="text-lg font-semibold">{categories[item.category]} · {states[item.status]}</h2>
    <p className="break-all">{item.number}</p>
    <p>Pelapor {item.reporter} · Penanggung jawab {item.owner ?? "belum ditetapkan"} · Prioritas {priorities[item.priority]}</p>
    {item.app_version && <p>Versi aplikasi {item.app_version}</p>}
    {item.resolved_at && <p>Selesai pada {date(item.resolved_at)}</p>}
    <ol className="divide-y">
      {item.history.map(e=><li key={e.revision} className="py-3">
        <p className="text-xs text-muted-foreground">{date(e.created_at)} · {e.sender==="reporter"?"Pelapor":"Penanggung jawab"} · {states[e.status]} · {priorities[e.priority]}</p>
        <p className="whitespace-pre-wrap break-words">{e.message}</p>
      </li>)}
    </ol>
  </>;
}

function Compose({item,queue,sent}:{item?:Detail;queue:boolean;sent:(t:Ticket)=>void}) {
  const [category,setCategory] = useState("access");
  const [message,setMessage] = useState("");
  const [priority,setPriority] = useState(item?.priority ?? "normal");
  const pending = useRef<{key:string;id:string}|null>(null);
  const send = useMutation({
    mutationFn:async (status:string)=>{
      const target = item ? path+"/"+item.id+(status?"/status":"/replies") : path;
      const body = {message:message.trim(),...(item?{revision:item.revision}:{category}),
        ...(status?{status}:{}),...(queue && status?{priority}:{})};
      const key = JSON.stringify(body);
      if (pending.current?.key!==key) pending.current={key,id:crypto.randomUUID()};
      const request_id = pending.current.id;
      if (queue) await stepUp();
      return api.post<Ticket>(target,{...body,request_id},{params:{queue}});
    },
    onSuccess:(t)=>{setMessage("");sent(t);},
  });
  if (item && !item.can_reply && !item.next.length) return null;
  const disabled = !message.trim() || send.isPending;
  return <fieldset disabled={send.isPending} className="space-y-3">
    {!item && <label className="block">Kategori
      <select className={input} value={category} onChange={e=>setCategory(e.target.value)}>
        {Object.entries(categories).map(([k,v])=><option key={k} value={k}>{v}</option>)}
      </select>
    </label>}
    {queue && !!item?.next.length && <label className="block">Prioritas saat mengubah status
      <select className={input} value={priority} onChange={e=>setPriority(e.target.value)}>
        {Object.entries(priorities).map(([k,v])=><option key={k} value={k}>{v}</option>)}
      </select>
    </label>}
    <label className="block">Pesan
      <textarea className={input} rows={4} maxLength={2000} value={message} onChange={e=>setMessage(e.target.value)}/>
    </label>
    <p>Jangan sertakan kata sandi, kode verifikasi, foto wajah atau data pribadi.</p>
    <div className="flex flex-wrap gap-2">
      {(!item || item.can_reply) && <Button disabled={disabled} onClick={()=>send.mutate("")}>{item?"Balas":"Kirim laporan"}</Button>}
      {item?.next.map(s=><Button key={s} disabled={disabled} onClick={()=>send.mutate(s)}>
        {s==="assigned"?"Ambil tiket":s==="reopened"?"Buka kembali":"Ubah ke "+states[s]}
      </Button>)}
    </div>
    {send.isError && <p role="alert">Pengiriman belum terkonfirmasi. Coba lagi dengan pesan yang sama atau perbarui riwayat untuk memeriksa status.</p>}
  </fieldset>;
}
