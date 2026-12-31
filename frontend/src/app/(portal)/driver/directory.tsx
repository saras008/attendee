"use client";

import Outsourcing from "./outsourcing";
import Placements from "./placements/form";

import { useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import Image from "next/image";
import { CarFront, IdCard, Plus, Settings2, ArrowRightLeft } from "lucide-react";
import { Transfers } from "./transfers";
import { PageHeader } from "@/components/shared/page-header";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { api } from "@/lib/api/client";
import { LicenseForm, RulesForm, VehicleForm, readSettings, upload, states,
  type Driver, type Vehicle, type Registry, type Org } from "./forms";

type Editor = {kind: "check"; driver: Driver} | {kind: "vehicle"; item?: Vehicle} | {kind: "license"; driver: Driver} |
  {kind: "settings"} | {kind: "document"; renewal?: {employee:string; id:string; license_class:string; expires_on:string}; number: string | null; photo: string};
const message = (error: unknown) => error instanceof Error ? error.message : "Permintaan gagal.";

export default function DriverDirectory({ placement = false }: { placement?: boolean }) {
  const [selected, setSelected] = useState("");
  const orgs = useQuery({queryKey: ["driver-organizations"], queryFn: () => api.get<Org[]>("driver/organizations")});
  const org = orgs.data?.find(o => o.id === selected) ?? orgs.data?.[0];
  return <section className="space-y-5">
    <PageHeader title={placement ? "Penempatan Driver" : "Administrasi Driver"} description={placement ? "Atur lokasi kerja, periode, mutasi dan akses PIC klien." : "Kelola SIM, perpindahan layanan dan aturan kerja pengemudi."}
      actions={org && <Select aria-label="Organisasi" className="sm:max-w-xs" value={org.id} onChange={e => setSelected(e.target.value)}>
        {orgs.data?.map(o => <option value={o.id} key={o.id}>{o.name}</option>)}</Select>} />
    {orgs.isError ? <p role="alert">{message(orgs.error)}</p> : org ?
      <Directory placement={placement} key={org.id} org={org} refresh={() => orgs.refetch()} /> :
      <p aria-busy={orgs.isLoading}>{orgs.isLoading ? "Memuat organisasi…" : "Tidak ada organisasi yang dapat dikelola."}</p>}
  </section>;
}

function Directory({org, refresh, placement}: {placement: boolean; org: Org; refresh: () => Promise<unknown>}) {

  const [tab, setTab] = useState("Kendaraan");
  const [term, setTerm] = useState("");
  const [editor, setEditor] = useState<Editor | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [result, setResult] = useState("");
  const root = "driver/organizations/" + org.id;
  const registry = useQuery({queryKey: ["driver-registry", org.id], enabled: org.driver_enabled,
    queryFn: () => api.get<Registry>(root + "/registry"), gcTime: 0, refetchOnWindowFocus: false});
  const data = registry.data;
  function open(next: Editor | null) {
    setEditor(next); setError(""); setNotice(""); setResult("");
  }
  async function perform(task: () => Promise<void>) {
    if (busy) return;
    setBusy(true); setError(""); setNotice("");
    try { await task(); } catch (e) { setError(message(e)); } finally { setBusy(false); }
  }
  if (!org.driver_enabled) return <section className="space-y-4 border-t py-6">
    <h2 className="font-semibold">Layanan Driver belum aktif untuk {org.name}</h2>
    <p className="text-sm text-slate-600">Aktivasi tidak memindahkan karyawan Manpower secara otomatis.</p>
    <Button disabled={busy} onClick={() => {
      if (window.confirm("Aktifkan layanan Driver untuk " + org.name + "?")) void perform(async () => {
        await api.put(root + "/activation"); await refresh();
      });
    }}>Aktifkan layanan Driver</Button>
    {error && <p role="alert">{error}</p>}
  </section>;
  if (registry.isError) return <p role="alert">{message(registry.error)} <Button variant="outline" onClick={() => registry.refetch()}>Coba lagi</Button></p>;
  if (!data) return <p aria-busy="true">Memuat data Driver…</p>;

  if (placement) return <Placements root={root} registry={data}/>;
  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    if (!editor || !data) return;
    void perform(async () => {
      if (editor.kind === "check") {
        setResult("");
        const check = await api.get<{eligible:boolean; reason:string}>(root + "/eligibility/" + editor.driver.id + "/" + form.get("vehicle"));
        setResult(check.eligible ? "SIM sesuai dan kendaraan aktif." : check.reason);
        return;
      }
      if (editor.kind === "vehicle") {
        const payload = Object.fromEntries(Array.from(form, ([key, value]) => [key, value || null]));
        await api.put(root + "/vehicles/" + (editor.item?.id ?? crypto.randomUUID()), {
          ...payload, version: editor.item?.version ?? 0, photo: await upload(form),
        });
      } else if (editor.kind === "license") {
        await api.put(root + "/licenses/" + editor.driver.id, {
          ...Object.fromEntries(form), version: editor.driver.version ?? 0, photo: await upload(form),
        });
      } else if (editor.kind === "settings") {
        await api.put(root + "/settings", readSettings(form, data.settings.version));
      }
      open(null); setNotice("Perubahan disimpan."); await registry.refetch();
    });
  }
  function renewal(id:string){
    void perform(async()=>{
      const details = await api.get<{id:string;license_class:string;expires_on:string;photo:string;number:string}>(root+"/renewals/"+id,{cache:"no-store"});
      open({kind:"document",photo:details.photo,number:details.number,renewal:{employee:id,...details}});
    });
  }
  function decideRenewal(id:string,key:string,approve:boolean){
    const reason=approve?"":window.prompt("Alasan pengembalian");
    if(reason===null)return;
    void perform(async()=>{
      await api.post(root+"/renewals/"+id,{id:key,approve,reason});
      open(null);await registry.refetch();
    });
  }
  function show(kind: string, id: string) {
    void perform(async () => {
      const result = await api.get<{number: string | null; photo: string}>(root + "/documents/" + kind + "/" + id, {cache:"no-store"});
      open({kind:"document", ...result});
    });
  }
  const vehicles = !data.outsourcing && tab === "Kendaraan";
  const matches = (text: string) => text.toLowerCase().includes(term.trim().toLowerCase());
  const fleet = data.vehicles.filter(v => matches([v.plate, v.brand, v.model, v.kind].join(" ")));
  const people = data.drivers.filter(d => matches(d.full_name + " " + d.employee_number));
  const ready = Object.keys(data.settings.accepted_classes).length > 0;
  const warning = data.drivers.filter(d => d.days_left === null || d.days_left <= 30).length;
  return <section className="space-y-4">
    <div className="flex flex-wrap items-center gap-3 border-b">
      {["Kendaraan", "SIM pengemudi"].map((title, i) => i === 0 && data.outsourcing ? null : <button key={title} aria-pressed={tab === title || (i === 1 && !!data.outsourcing && tab === "Kendaraan")}
        className="flex items-center gap-2 border-b-2 border-transparent py-3 text-sm text-slate-600 aria-pressed:border-primary aria-pressed:font-semibold aria-pressed:text-primary"
        onClick={() => {setTab(title); setTerm(""); open(null);}}>
        {i ? <IdCard size={17}/> : <CarFront size={17}/>}{title} · {i ? data.drivers.length : data.vehicles.length}
      </button>)}
      <button className="flex gap-2 items-center border-b-2 border-transparent py-3 text-sm text-slate-600 aria-pressed:border-primary aria-pressed:font-semibold aria-pressed:text-primary"
        aria-pressed={tab === "transfer"} onClick={() => {setTab("transfer"); open(null);}}><ArrowRightLeft size={17}/>Perpindahan</button>
      <button className="py-3 text-sm aria-pressed:font-semibold" aria-pressed={tab==="contracts"} onClick={() => {setTab("contracts"); open(null);}}>Kontrak &amp; kebutuhan</button>
      <Button className="mb-1 sm:ml-auto" variant="ghost" onClick={() => open({kind:"settings"})}><Settings2/>Pengaturan HR</Button>
    </div>
    {tab === "contracts" ? <Outsourcing root={root} reload={() => window.location.reload()}/> : tab === "transfer" ? <Transfers root={root} today={data.today} saved={() => registry.refetch()}/> : <>
    {!ready && vehicles && <p className="text-sm text-slate-600">Tambahkan jenis kendaraan dan golongan SIM di Pengaturan HR sebelum mendaftarkan kendaraan.</p>}
    {!vehicles && warning > 0 && <p className="text-sm text-amber-800">{warning} pengemudi belum memiliki data SIM, sudah kedaluwarsa, atau masa berlakunya tersisa paling lama 30 hari.</p>}
    <div className="flex flex-wrap gap-3">
      <Input className="max-w-sm" type="search" aria-label="Cari" placeholder={vehicles ? "Cari nomor polisi, merek, atau tipe" : "Cari nama atau nomor karyawan"}
        value={term} onChange={e => setTerm(e.target.value)}/>
      {vehicles && <Button className="sm:ml-auto" disabled={!ready} onClick={() => open({kind:"vehicle"})}><Plus/>Tambah kendaraan</Button>}
    </div>
    {notice && <p role="status" className="text-sm text-emerald-700">{notice}</p>}
    {error && !editor && <p role="alert" className="text-sm text-red-700">{error}</p>}
    <div className="overflow-x-auto rounded-lg border bg-white">
      <table className="w-full text-left text-sm [&_td]:px-4 [&_td]:py-3 [&_th]:whitespace-nowrap [&_th]:px-4 [&_th]:py-3 [&_th]:font-medium">
        <thead className="bg-slate-50 text-slate-600"><tr>{(vehicles ?
          ["Nomor polisi","Kendaraan","Odometer","Status","Tindakan"] :
          ["Pengemudi","Kategori","SIM","Berlaku hingga","Tindakan"]).map(h => <th key={h}>{h}</th>)}</tr></thead>
        <tbody className="divide-y">
          {vehicles ? fleet.map(v => <tr key={v.id}>
            <td className="font-semibold tracking-wide">{v.plate}</td><td>{v.brand} {v.model}<div className="text-xs text-slate-500">{v.kind}{v.responsible && " · "+v.responsible}</div></td>
            <td>{v.odometer == null ? "—" : v.odometer.toLocaleString("id-ID") + " km"}</td>
            <td className={v.status === "active" ? "text-emerald-700" : "text-slate-600"}>{states[v.status]}</td>
            <td><Button variant="outline" size="sm" onClick={() => open({kind:"vehicle", item:v})}>{v.status === "temporary" ? "Verifikasi" : "Ubah"}</Button>
              {v.has_photo && <Button disabled={busy} variant="ghost" size="sm" onClick={() => show("vehicle",v.id)}>Foto</Button>}</td>
          </tr>) : people.map(d => <tr key={d.id}>
            <td className="font-medium">{d.full_name}<div className="text-xs text-slate-500">{d.employee_number}</div></td>
            <td>{d.category ?? "—"}</td><td>{d.license_class ?? "—"}</td>
            <td className={d.days_left == null || d.days_left < 0 ? "text-red-700" : d.days_left <= 30 ? "text-amber-700" : ""}>
              {d.expires_on ?? "Belum tercatat"}{d.days_left != null && d.days_left < 0 && " · Kedaluwarsa"}</td>
            <td>{d.pending_renewal ? <Button size="sm" disabled={busy} onClick={()=>renewal(d.id)}>Tinjau pembaruan</Button> :
              <Button variant="outline" size="sm" onClick={() => open({kind:"license",driver:d})}>{d.version ? "Perbarui" : "Catat SIM"}</Button>}
              {!!data.vehicles.length && <Button variant="ghost" size="sm" onClick={() => open({kind:"check",driver:d})}>Cek kendaraan</Button>}
              {d.version && <Button disabled={busy} variant="ghost" size="sm" onClick={() => show("license",d.id)}>Lihat SIM</Button>}</td>
          </tr>)}
          {!(vehicles ? fleet : people).length && <tr><td colSpan={5} className="text-center text-slate-500">
            {term ? "Tidak ada hasil yang cocok." : vehicles ? "Belum ada kendaraan." : "Belum ada karyawan aktif di layanan Driver."}
          </td></tr>}
        </tbody>
      </table>
    </div>
    </>}
    <Dialog open={!!editor} onOpenChange={visible => {if (!visible && !busy) open(null);}}>
      {editor && <DialogContent className="max-w-2xl">
        <DialogTitle>{editor.kind === "check" ? "Kecocokan SIM · " + editor.driver.full_name : editor.kind === "vehicle" ? editor.item?.plate ?? "Tambah kendaraan" : editor.kind === "license" ?
          "SIM · " + editor.driver.full_name : editor.kind === "settings" ? "Pengaturan HR" : "Dokumen terbatas"}</DialogTitle>
        <DialogDescription>{org.name} · {editor.kind === "check" ? "Periksa status kendaraan dan golongan SIM." : editor.kind === "document" ? "Akses ini tercatat dalam log audit." : "Periksa data sebelum menyimpan."}</DialogDescription>
        {editor.kind === "document" ? <>
          {editor.renewal && <>
            <p>Golongan {editor.renewal.license_class} · Berlaku hingga {editor.renewal.expires_on}</p>
            <div className="flex gap-2">{[true,false].map(ok=><Button key={String(ok)} disabled={busy}
              variant={ok?"default":"outline"} onClick={()=>decideRenewal(editor.renewal!.employee,editor.renewal!.id,ok)}>
              {ok?"Verifikasi SIM":"Kembalikan"}</Button>)}</div>
            {error && <p role="alert">{error}</p>}
          </>}
          {editor.number && <p>Nomor SIM {editor.number}</p>}
          <Image src={editor.photo} width={640} height={400} unoptimized alt="Dokumen yang dipilih" className="max-h-[55vh] w-full object-contain"/>
        </> : <form onSubmit={save} className="space-y-4">
          {editor.kind === "check" ? <>
            <Select name="vehicle" disabled={busy} aria-label="Kendaraan" onChange={() => {setResult(""); setError("");}}>
              {data.vehicles.map(v => <option key={v.id} value={v.id}>{v.plate} · {v.model}</option>)}
            </Select>
            {result && <p role="status">{result}</p>}
          </> : editor.kind === "vehicle" ? <VehicleForm data={data} item={editor.item}/> :
            editor.kind === "license" ? <LicenseForm data={data} driver={editor.driver}/> : <RulesForm outsourcing={data.outsourcing} clients={data.clients} rules={data.settings}/>}
          {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
          <div className="flex justify-end gap-2"><Button type="button" variant="outline" disabled={busy} onClick={() => open(null)}>{editor.kind === "check" ? "Tutup" : "Batal"}</Button>
            <Button disabled={busy}>{busy ? "Memproses…" : editor.kind === "check" ? "Periksa" : "Simpan"}</Button></div>
        </form>}
      </DialogContent>}
    </Dialog>
  </section>;
}
