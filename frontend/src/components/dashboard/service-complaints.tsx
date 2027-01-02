"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useSession } from "@/hooks/use-session";
import { api } from "@/lib/api/client";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

const path = "service-complaints";
const states = {open:"Baru",assigned:"Sedang ditangani",verification:"Menunggu verifikasi",closed:"Selesai"};
const types = {quality:"Kualitas",staffing:"Personel",safety:"Keselamatan",conduct:"Perilaku",other:"Lainnya"};
const priority = {normal:"Biasa",high:"Tinggi",critical:"Kritis"};
const actions = {accept:"Terima",submit:"Ajukan verifikasi",verify:"Verifikasi dan tutup",return:"Minta perbaikan",reopen:"Buka kembali"};
const events = {open:"Pengaduan dicatat",accept:"Pengaduan diterima",submit:"Tindakan diajukan",verify:"Selesai",return:"Perbaikan diminta",reopen:"Dibuka kembali"};
type Scope = { scopeKey: readonly unknown[]; officeId?: string | null; organizationId?: string | null; serviceLine?: string | null };
type Item = {
  id:string; contract_id:string; incident?:string; revision?:number;
  category:keyof typeof types; priority:keyof typeof priority; status:keyof typeof states;
  history:{ action:keyof typeof events; at:string; note?:string; response?:string; evidence?:string }[];
  actions?:(keyof typeof actions)[];
};
type List = { contracts:Record<string,string>; items:Item[]; more:boolean };

function Panel({scope, viewer}:{scope:Scope; viewer:boolean}) {
  const [page,setPage] = useState(1);
  const [open,setOpen] = useState(false);
  const cache = useQueryClient();
  const query = useQuery({
    queryKey:["service-complaints",scope,viewer,page], retry:false, gcTime:0, enabled:open,
    queryFn:({signal})=>api.get<List>(path, {signal,params:{
      office_id:scope.officeId || undefined, organization_id:scope.organizationId || undefined,
      service_line:scope.serviceLine || undefined,page,
    }}),
  });
  const send = useMutation({
    mutationFn:({id,body}:{id?:string;body:Record<string,unknown>}) => api.post(id ? path+"/"+id : path,body),
    onSuccess: async (_,variables)=>{
      if(!variables.id) setPage(1);
      await cache.invalidateQueries({queryKey:["service-complaints"]});
    },
  });
  return <details className="rounded-lg border border-line bg-white p-4 text-sm" onToggle={e=>setOpen(e.currentTarget.open)}>
    <summary className="cursor-pointer font-semibold text-ink">Pengaduan layanan</summary>
    {open && (query.isError ? <div role="alert">Pengaduan tidak tersedia. <Button variant="outline" size="sm" onClick={()=>query.refetch()}>Coba lagi</Button></div> :
      !query.data ? <p role="status">Memuat pengaduan…</p> : <div className="mt-4 space-y-3">
        {!viewer && Object.keys(query.data.contracts).length>0 && <form className="grid gap-2 sm:grid-cols-2" onSubmit={e=>{
          e.preventDefault();
          const form=e.currentTarget;
          send.mutate({body:Object.fromEntries(new FormData(form))},{onSuccess:()=>form.reset()});
        }}>
          <label className="sm:col-span-2">Kontrak<select required name="contract_id" className="ops-field">
            <option value="">Pilih kontrak aktif</option>
            {Object.entries(query.data.contracts).map(([key,label])=><option key={key} value={key}>{label}</option>)}
          </select></label>
          <label>Kategori<select name="category" className="ops-field">{Object.entries(types).map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></label>
          <label>Prioritas<select name="priority" className="ops-field">{Object.entries(priority).map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></label>
          <label>Referensi kejadian<Input required minLength={3} maxLength={80} name="incident"/></label>
          <label>Catatan internal<Input required minLength={3} maxLength={500} name="note"/></label>
          <Button disabled={send.isPending}>Catat pengaduan</Button>
        </form>}
        {send.isError && <p role="alert">{send.error.message}</p>}
        {query.data.items.length===0 && <p>Belum ada pengaduan pada halaman ini.</p>}
        {query.data.items.map(row=><details key={row.id + "-" + row.revision} className="border-t pt-3">
          <summary className="cursor-pointer">{query.data.contracts[row.contract_id]} · {row.incident ?? row.id.slice(0,8)} · {types[row.category]} · {priority[row.priority]} · {states[row.status]}</summary>
          <ol className="my-2 space-y-1 text-xs">{row.history.map((event,index)=><li key={index}>
            {new Date(event.at).toLocaleString("id-ID",{timeZoneName:"short"})} · {events[event.action]}
            {!viewer && event.note && " · " + event.note}
            {!viewer && event.evidence && " · Bukti " + event.evidence}
            {event.response && <p>Tanggapan untuk klien · {event.response}</p>}
          </li>)}</ol>
          {!viewer && !!row.actions?.length && <form className="space-y-2" onSubmit={e=>{
            e.preventDefault();
            const action=((e.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null)?.value;
            if(action) send.mutate({id:row.id,body:{...Object.fromEntries(new FormData(e.currentTarget)),action,revision:row.revision}});
          }}>
            <label>Catatan tindakan internal<Input name="note" required minLength={3} maxLength={500}/></label>
            {row.actions.includes("submit") && <label>Referensi bukti internal<Input name="evidence" required minLength={3} maxLength={100}/></label>}
            {row.actions.includes("verify") && <label>Tanggapan publik untuk klien saat ditutup<Input name="response" maxLength={400}/></label>}
            <div className="flex flex-wrap gap-2">{row.actions.map(a=><Button size="sm" value={a} type="submit" disabled={send.isPending} key={a}>{actions[a]}</Button>)}</div>
          </form>}
        </details>)}
        {(query.data.more || page>1) && <div className="flex items-center gap-2">
          <Button variant="outline" disabled={page===1} onClick={()=>setPage(page-1)}>Sebelumnya</Button>Halaman {page}
          <Button variant="outline" disabled={!query.data.more} onClick={()=>setPage(page+1)}>Berikutnya</Button>
        </div>}
      </div>)}
  </details>;
}

export function ServiceComplaints(scope:Scope) {
  const permissions=useSession().session?.permissions;
  if (!permissions?.release_features?.client_complaints) return null;
  const roles=permissions.roles;
  const viewer=roles.length===1 && roles.includes("client_viewer");
  if (viewer && !permissions.release_features.client_portal) return null;
  if (!viewer && (!roles.some(r=>["super_admin","hr_admin","office_admin"].includes(r)) || roles.some(r=>["client_viewer","auditor"].includes(r)))) return null;
  return <Panel key={JSON.stringify([scope,viewer])} scope={scope} viewer={viewer}/>;
}
