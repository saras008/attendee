"use client";

import Link from "next/link";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { api } from "@/lib/api/client";

type Item = { id: string; name: string };
type Data = {
  day: string; service: string; offices: Item[]; posts: (Item & {office_id:string})[];
  documents: {id:string|null; code:string; valid_from:string|null; expires_on:string|null;
    state:"expired"|"today"|"valid"|"future"|"expiring"; days:number|null}[];
  rules: {id:string; code:string; mandatory:boolean; office_id:string|null; post_id:string|null; reminders:number[]; met:boolean}[];
};
const labels = {expired:"Kedaluwarsa", today:"Berakhir hari ini", valid:"Berlaku", future:"Belum berlaku", expiring:"Segera berakhir"};

export function QualificationPanel({ employeeId, scope }: { employeeId:string; scope:string }) {
  const cache = useQueryClient();
  const path = "employees/" + employeeId + "/qualifications";
  const list = useQuery({ queryKey:["qualifications", employeeId, scope], queryFn:()=>api.get<Data>(path), retry:false });
  const [expanded, setExpanded] = useState(false);
  const reminders = useQuery({
    queryKey:["qualifications", employeeId, scope, "reminders"],
    queryFn:()=>api.get<{employee_id:string;name:string;code:string;expires_on:string;days:number}[]>(path+"/reminders"),
    enabled:expanded, retry:false,
  });
  const [site, setSite] = useState("");
  const [post, setPost] = useState("");
  const [confirm, setConfirm] = useState("");
  const action = useMutation({
    mutationFn:async ({ suffix, body }:{suffix:string; body?:object; form?:HTMLFormElement})=>{
      if (body) await api.post(path + suffix,body);
      else await api.delete(path + suffix);
    },
    onSuccess:async (_,input)=>{
      input.form?.reset();
      setSite(""); setPost(""); setConfirm("");
      await cache.invalidateQueries({queryKey:["qualifications"]});
      await cache.invalidateQueries({queryKey:["employment", employeeId]});
    },
  });
  if (list.isError) return <p role="alert">Kompetensi gagal dimuat. <Button onClick={()=>void list.refetch()}>Coba lagi</Button></p>;
  if (!list.data) return <p>Memuat kompetensi…</p>;
  const data = list.data;
  const busy = action.isPending;
  function remove(suffix:string, title:string){
    return <Button type="button" variant="outline" disabled={busy} onClick={()=>{
      if (confirm===suffix) action.mutate({suffix});
      else setConfirm(suffix);
    }}>{confirm===suffix ? "Konfirmasi pencabutan" : title}</Button>;
  }
  return <Card className="mb-4">
    <CardHeader><CardTitle>Kompetensi dan masa berlaku</CardTitle></CardHeader>
    <CardContent className="space-y-4 text-sm">
      <p>Per {data.day} · SIM mengikuti Administrasi Driver. Catat kode kompetensi atau jenis dokumen tanpa nomor dan isi dokumen.</p>
      <Button variant="outline" aria-expanded={expanded} onClick={()=>setExpanded(!expanded)}>Pengingat seluruh layanan {data.service}</Button>
      {expanded && <div className="max-h-64 overflow-auto rounded-md border p-3">
        {reminders.isError ? <p role="alert">Pengingat gagal dimuat.</p> : !reminders.data ? "Memuat…" : !reminders.data.length ? "Tidak ada dokumen jatuh tempo." :
          reminders.data.map(item=><p className="border-b py-2" key={item.employee_id + item.code}>
            <Link href={"/employees/"+item.employee_id} className="underline">{item.name}</Link> · {item.code} · {item.expires_on} · {item.days<0?"Kedaluwarsa":item.days===0?"Berakhir hari ini":item.days+" hari lagi"}
          </p>)}
      </div>}
      {!data.documents.length && <p>Belum ada bukti tercatat.</p>}
      {data.documents.map(doc=><div key={doc.id ?? "SIM"} className="flex flex-wrap items-center justify-between gap-2 border-b pb-2">
        <div><strong>{doc.code}</strong> · {doc.valid_from ?? "Registrasi Driver"} – {doc.expires_on ?? "Tanpa batas"}
          <p className={doc.state==="valid"?"text-emerald-700":"font-medium"}>{labels[doc.state]}{doc.state==="expiring" ? " · "+doc.days+" hari lagi" : ""}</p></div>
        {doc.id && remove("/documents/"+doc.id,"Cabut bukti")}
      </div>)}
      <details><summary className="cursor-pointer font-medium">Catat bukti terverifikasi</summary>
        <form className="mt-3 grid items-end gap-3 sm:grid-cols-2" onSubmit={e=>{
          e.preventDefault();
          const form=e.currentTarget, fields=new FormData(form);
          action.mutate({suffix:"",form,body:{code:fields.get("code"),valid_from:fields.get("start"),expires_on:fields.get("end")||null}});
        }}>
          <label>Kode dokumen atau kompetensi<Input required name="code" placeholder="KTA, KONTRAK, P3K" pattern="[A-Za-z][A-Za-z0-9_\-]{1,59}" /></label>
          <label>Berlaku mulai<Input required type="date" name="start" /></label>
          <label>Berlaku sampai (opsional)<Input type="date" name="end" /></label>
          <Button disabled={busy} type="submit">Simpan bukti</Button>
        </form>
      </details>
      <h3 className="border-t pt-3 font-semibold">Persyaratan layanan {data.service}</h3>
      <p>Daftar ini mencakup semua lokasi layanan. Persyaratan wajib diperiksa kembali sesuai lokasi, pos dan tanggal tugas.</p>
      {data.rules.map(rule=><div key={rule.id} className="flex flex-wrap items-center justify-between gap-2 rounded-md border p-3">
        <div><strong>{rule.code} · {rule.mandatory?"Wajib":"Tambahan"}</strong> · {rule.met?"Terpenuhi":"Belum terpenuhi"}
          <p>{rule.office_id ? data.offices.find(o=>o.id===rule.office_id)?.name ?? "Lokasi nonaktif":"Semua lokasi"}
            {rule.post_id && " · "+(data.posts.find(p=>p.id===rule.post_id)?.name ?? "Pos nonaktif")}</p>
          <p>Pengingat {rule.reminders.join(", ")} hari sebelumnya</p></div>
        {remove("/rules/"+rule.id,"Cabut aturan")}
      </div>)}
      <details><summary className="cursor-pointer font-medium">Atur persyaratan layanan</summary>
        <p className="my-2">Aturan berlaku untuk semua karyawan layanan ini dalam lingkup yang dipilih. Aturan tambahan tidak membatalkan persyaratan wajib lainnya.</p>
        <form className="grid items-end gap-3 sm:grid-cols-2" onSubmit={e=>{
          e.preventDefault();
          const form=e.currentTarget, fields=new FormData(form);
          action.mutate({suffix:"/rules",form,body:{code:fields.get("code"), mandatory:fields.get("type")==="required",
            office_id:site||null, post_id:post||null,reminders:String(fields.get("days")).split(",").map(Number)}});
        }}>
          <label>Kode persyaratan<Input name="code" required placeholder="SIM" pattern="[A-Za-z][A-Za-z0-9_\-]{1,59}" /></label>
          <label>Jenis<Select name="type"><option value="optional">Tambahan</option><option value="required">Wajib</option></Select></label>
          <label>Lingkup lokasi<Select value={site} onChange={e=>{setSite(e.target.value);setPost("");}}>
            <option value="">Semua lokasi</option>{data.offices.map(o=><option key={o.id} value={o.id}>{o.name}</option>)}</Select></label>
          <label>Lingkup pos<Select value={post} disabled={!site} onChange={e=>setPost(e.target.value)}>
            <option value="">Semua pos</option>{data.posts.filter(p=>p.office_id===site).map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</Select></label>
          <label>Pengingat (hari)<Input name="days" required defaultValue="90,60,30,14,7" /></label>
          <Button disabled={busy} type="submit">Simpan aturan layanan</Button>
        </form>
      </details>
      {action.isError && <p role="alert">{action.error.message}</p>}
      {action.isSuccess && <p role="status">Perubahan tersimpan.</p>}
    </CardContent>
  </Card>;
}
