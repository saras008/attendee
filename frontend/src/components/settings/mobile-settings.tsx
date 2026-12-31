"use client";

import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import { stepUp } from "@/lib/auth/passkeys";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

const path = "/admin/mobile-config";
const labels: Record<string,string> = {
  attendance:"Absensi masuk", patrol:"Patroli", cleaning:"Kebersihan", driver:"Driver",
  visitors:"Tamu", leave:"Cuti", sos:"SOS", announcements:"Pengumuman", corrections:"Koreksi",
  brand_color:"Warna identitas", brand_logo:"Logo organisasi", hr_phone:"Nomor HR", operations_phone:"Bantuan operasional",
  minimum_version:"Versi tampilan lama", minimum_build:"Build minimum", critical_build:"Build minimum kritis", recommended_build:"Build yang disarankan", latest_build:"Build terbaru", rollout_percent:"Persentase peluncuran", branding:"Nama tampilan", emergency:"Nomor darurat",
};
const sources: Record<string,string> = { platform:"Platform", organization:"Organisasi", service:"Layanan", office:"Lokasi", default:"Bawaan" };
const fields: Record<string,string> = { platform:"minimum_version", organization:"branding", office:"emergency" };
type Values = Record<string,boolean|string>;
type Effective = Record<string,{ value:boolean|string; source:string; version:number; activated_at:string|null }>;
type Snapshot = {base:number; values:Values; effective:Effective; history:{
  version:number; reason:string; activated_at:string; restored_from:number|null;
}[]};
type Preview = {fingerprint:string; before:Values; after:Values; effective:Effective;
  impact:{employees:number; offices:number; assignments:number}};
const show = (value?: boolean|string) => value === undefined ? "Warisi" : typeof value === "boolean" ? value ? "Aktif" : "Nonaktif" : value;
const date = (s:string) => new Date(s).toLocaleString("id-ID");

export function MobileSettings({actor, scope}:{actor:string; scope:string}) {
  const config = useQuery({
    queryKey:["mobile-settings",actor,scope], gcTime:0,
    queryFn:() => api.get<Snapshot>(path,{params:{scope}}),
  });
  if (config.isError) return <p role="alert">Pengaturan tidak dapat dimuat.</p>;
  if (!config.data) return <p>Memuat pengaturan…</p>;
  return <Editor key={JSON.stringify([actor,scope,config.data.base])} scope={scope} data={config.data} reload={() => config.refetch()} />;
}

function Editor({scope,data,reload}:{scope:string;data:Snapshot;reload:()=>void}) {
  const [values,setValues] = useState(data.values);
  const [reading,setReading] = useState(false);
  const [logoError,setLogoError] = useState(false);
  const [reason,setReason] = useState("");
  const field = fields[scope.split(":")[0]];
  const preview = useMutation({
    mutationFn: (restore?:number) => api.post<Preview>(path+"/preview", {
      scope, base:data.base, reason, ...(restore === undefined ? {values} : {restore}),
    }),
  });
  const apply = useMutation({
    mutationFn: async () => {
      await stepUp();
      return api.post(path+"/apply", {scope, base:data.base, reason, fingerprint:preview.data?.fingerprint,
        ...(preview.variables === undefined ? {values} : {restore:preview.variables})});
    },
    onSuccess:reload,
  });
  function change(key:string,value?:string|boolean) {
    const next = {...values};
    if (value === undefined || value === "") delete next[key];
    else next[key] = value;
    setValues(next);
    preview.reset();
    apply.reset();
  }
  function upload(file?:File) {
    if (!file) return;
    preview.reset();
    setLogoError(false);
    if(file.size>24576 || file.type!=="image/png") {setLogoError(true);return;}
    const reader = new FileReader();
    setReading(true);
    reader.onerror=()=>setLogoError(true);
    reader.onload=()=>change("brand_logo",String(reader.result).split(",")[1]);
    reader.onloadend=()=>setReading(false);
    reader.readAsDataURL(file);
  }
  const result = preview.data;
  const ready = reason.trim().length >= 3;
  return <fieldset className="min-w-0 space-y-4 rounded-xl border p-4 text-sm" disabled={reading || preview.isPending || apply.isPending}>
    <h2 className="text-lg font-semibold">Pengaturan · versi {data.base}</h2>
    <p>Nilai aktif tetap mengikuti batas induk, penugasan, izin dan kebijakan absensi. Simulasi menunjukkan cakupan potensial pada tingkat yang dipilih.</p>
    {Object.entries(data.effective).map(([key,item]) =>
      <div className="grid gap-2 border-b pb-2 sm:grid-cols-3" key={key}>
        <label htmlFor={key}>{labels[key]}</label>
        {typeof item.value === "boolean" ? <select className="rounded border bg-background p-1" id={key}
          value={String(values[key] ?? "")} onChange={e=>change(key,e.target.value==="" ? undefined : e.target.value==="true")}>
          <option value="">Warisi</option><option value="true">Aktif</option><option value="false">Nonaktif</option>
        </select> : <span/>}
        <span>{key==="brand_logo"?"PNG":show(item.value)} · {sources[item.source.split(":")[0]]} v{item.version} {item.activated_at && date(item.activated_at)}</span>
      </div>)}
    {field && <label className="block">Atur {labels[field]}
      <Input value={String(values[field] ?? "")} placeholder={field==="minimum_version"?"1.0.0":"Kosongkan untuk mewarisi"} onChange={e=>change(field,e.target.value)}/>
    </label>}
    {scope.startsWith("organization:") && <div className="grid gap-3 sm:grid-cols-2">
      <label>Warna identitas<Input maxLength={7} placeholder="#123456" value={String(values.brand_color??"")} onChange={e=>change("brand_color",e.target.value)}/></label>
      <label>Nomor HR<Input type="tel" maxLength={16} value={String(values.hr_phone??"")} onChange={e=>change("hr_phone",e.target.value)}/></label>
      <p className="sm:col-span-2">Gunakan warna gelap dengan kontras minimal 4,5 terhadap putih. Nomor kontak berisi 3–15 digit dengan awalan + opsional.</p>
      <label>Logo organisasi (PNG, maksimal 24 KiB dan 256 × 256)<Input type="file" accept="image/png" onChange={e=>{upload(e.target.files?.[0]);e.target.value="";}}/></label>
      {logoError && <p role="alert">Pilih PNG yang sesuai batas ukuran.</p>}
      {typeof values.brand_logo==="string" && <div className="flex items-center gap-3">
        <div role="img" aria-label="Pratinjau logo" className="size-14 rounded bg-contain bg-center bg-no-repeat" style={{backgroundImage:"url(data:image/png;base64,"+values.brand_logo+")"}}/>
        <Button variant="outline" onClick={()=>change("brand_logo")}>Hapus logo</Button>
      </div>}
    </div>}
    {scope.startsWith("office:") && <label className="block">Bantuan operasional<Input type="tel" maxLength={16} value={String(values.operations_phone??"")} onChange={e=>change("operations_phone",e.target.value)}/></label>}
    {scope === "platform" && <fieldset className="grid gap-3 sm:grid-cols-2">
      <legend className="font-semibold">Peluncuran Android</legend>
      <p className="sm:col-span-2">Isi build terbaru dan persentase untuk memulai. Minimum biasa memerlukan uji pemulihan antrean. Minimum kritis berlaku bagi semua pengguna dan tidak dapat diturunkan. Pilih Jeda untuk menghentikan peluncuran tanpa mengubah batas kritis.</p>
      {["latest_build","recommended_build","minimum_build","critical_build"].map(key =>
        <label key={key}>{labels[key]}<Input inputMode="numeric" maxLength={10} value={String(values[key] ?? "")} onChange={e=>change(key,e.target.value)}/></label>)}
      <label>Persentase peluncuran
        <select className="ml-2 rounded border bg-background p-1" value={String(values.rollout_percent ?? "")} onChange={e=>change("rollout_percent",e.target.value)}>
          <option value="">Belum diatur</option><option value="0">Jeda</option>
          {[5,20,50,100].map(n=><option key={n} value={n}>{n}%</option>)}
        </select>
      </label>
    </fieldset>}
    <label className="block">Alasan perubahan
      <Input maxLength={500} value={reason} onChange={e=>{setReason(e.target.value);preview.reset();apply.reset();}}/>
    </label>
    <Button disabled={!ready} onClick={()=>preview.mutate(undefined)}>Simulasikan perubahan</Button>
    {result && <section className="space-y-2 rounded-lg bg-muted p-4">
      <h3 className="font-semibold">{preview.variables === undefined ? "Pratinjau" : "Pemulihan versi "+preview.variables}</h3>
      <p>{result.impact.employees} petugas · {result.impact.offices} lokasi · {result.impact.assignments} penugasan</p>
      {Object.keys(labels).filter(k=>result.before[k]!==result.after[k]).map(k=>
        k==="brand_logo" ? <p key={k}>Logo organisasi akan {result.after[k]?"dipasang":"dihapus"}.</p> :
        <p key={k}>{labels[k]} · {show(result.before[k])} → {show(result.after[k])} (efektif {show(result.effective[k]?.value)})</p>)}
      <Button onClick={()=>apply.mutate()}>Verifikasi dan terapkan</Button>
    </section>}
    {preview.isError && <p role="alert">Simulasi gagal. Periksa perubahan, format nilai dan versi terbaru.</p>}
    {apply.isError && <p role="alert">{/persetujuan|Pusat keamanan/i.test(apply.error.message) ? "Menunggu persetujuan independen. Terapkan kembali setelah disetujui." : "Penerapan gagal. Periksa verifikasi dan muat ulang versi sebelum simulasi ulang."}</p>}
    <Button variant="outline" onClick={()=>{preview.reset();reload();}}>Muat ulang</Button>
    <h3 className="font-semibold">Riwayat perubahan</h3>
    {data.history.map(row=><div key={row.version} className="flex flex-wrap items-center justify-between gap-2">
      <span>v{row.version} · {date(row.activated_at)} · {row.reason} {row.restored_from !== null && "· dari v"+row.restored_from}</span>
      {row.version!==data.base && <Button variant="outline" disabled={!ready} onClick={()=>preview.mutate(row.version)}>Simulasikan pemulihan v{row.version}</Button>}
    </div>)}
    {data.base>0 && <Button variant="outline" disabled={!ready} onClick={()=>preview.mutate(0)}>Simulasikan pemulihan bawaan</Button>}
  </fieldset>;
}
