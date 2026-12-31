import { useState } from "react";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Button } from "@/components/ui/button";

type Named = { id: string; name: string };
export type Org = Named & { driver_enabled: boolean };
export type Vehicle = {
  id: string; responsible?: string; has_photo: boolean; plate: string; model: string; brand: string; kind: string; year: number | null;
  color: string | null; ownership: string; status: string; office_id: string | null;
  client_id: string | null; version: number; odometer: number | null;
};
export type Driver = {
  pending_renewal?: boolean;
  id: string; full_name: string; employee_number: string; category: string | null;
  expires_on: string | null; days_left: number | null; version: number | null; license_class: string | null;
};
const numeric = {
  automatic_break_minutes: "Istirahat otomatis jika shift tidak menentukan (menit)",
  normal_minutes: "Kerja normal (menit)", overtime_minutes: "Ambang lembur (menit)",
  trip_minutes: "Batas perjalanan (menit)", max_distance_km: "Jarak wajar (km)",
};
const switches = {
  spontaneous: "Perjalanan spontan", temporary: "Kendaraan sementara",
  offline: "Pencatatan luring sesuai izin perangkat", unscheduled: "Tugas tanpa jadwal",
};
type Settings = Record<keyof typeof numeric, number> & Record<keyof typeof switches, boolean> & {
  version: number; categories: string[]; accepted_classes: Record<string, string[]>;
  signature_clients?: string[]; work_mode: string; break_mode: string;
  location: { mode: string; latitude: number | null; longitude: number | null; radius_meters: number | null };
};
export type Registry = {
  outsourcing?: boolean;
  drivers: Driver[]; vehicles: Vehicle[]; settings: Settings; clients: Named[]; offices: Named[]; today: string;
};
export const states: Record<string, string> = {active: "Aktif", maintenance: "Perawatan", inactive: "Nonaktif", temporary: "Sementara"};
const grid = "grid gap-4 sm:grid-cols-2 text-sm [&_label]:grid [&_label]:gap-1.5 [&_label]:content-start";
const csv = (text: string) => Array.from(new Set(text.split(",").map(s => s.trim()).filter(Boolean)));
export function readSettings(form: FormData, version: number) {
  const mode = form.get("mode");
  const accepted_classes: Record<string, string[]> = Object.create(null);
  const names = form.getAll("kind");
  const codes = form.getAll("classes");
  names.forEach((name, i) => {
    const kind = String(name).trim();
    if (!kind && !codes[i]) return;
    if (!kind || !csv(String(codes[i])).length || accepted_classes[kind]) throw new Error("Periksa jenis kendaraan dan golongan SIM. Setiap jenis hanya boleh muncul sekali.");
    accepted_classes[kind] = csv(String(codes[i]));
  });
  return {
    signature_clients: form.getAll("signature_clients").map(String),
    version, categories: csv(String(form.get("categories"))), accepted_classes,
    location: {mode, radius_meters: form.get("radius") || null,
      latitude: form.get("latitude") || null, longitude: form.get("longitude") || null},
    work_mode: form.get("work_mode"), break_mode: form.get("break_mode"),
    ...Object.fromEntries(Object.keys(numeric).map(k => [k, Number(form.get(k))])),
    ...Object.fromEntries(Object.keys(switches).map(k => [k, form.has(k)])),
  };
}

export function RulesForm({rules, clients, outsourcing}: {outsourcing?:boolean; rules: Settings; clients: Named[]}) {
  const [mode, setMode] = useState(rules.location.mode);
  const [rows, setRows] = useState(Math.max(1, Object.keys(rules.accepted_classes).length));
  return <div className={grid}>
    {!outsourcing && clients.length > 0 && <fieldset className="sm:col-span-2">
      <legend>Wajib tanda tangan penumpang saat selesai</legend>
      {clients.map(c => <label key={c.id} className="block"><input type="checkbox" name="signature_clients"
        value={c.id} defaultChecked={rules.signature_clients?.includes(c.id)} /> {c.name}</label>)}
    </fieldset>}
    <label className="sm:col-span-2">Kategori pengemudi, pisahkan dengan koma
      <Input required name="categories" defaultValue={rules.categories.join(", ")} /></label>
    <fieldset hidden={outsourcing} className="space-y-2 sm:col-span-2">
      <legend className="mb-1 font-semibold">Jenis kendaraan dan golongan SIM yang diterima</legend>
      {Array.from({length: rows}, (_, i) => {
        const [kind, classes] = Object.entries(rules.accepted_classes)[i] ?? ["", []];
        return <div key={i} className="flex gap-2">
          <Input aria-label={"Jenis kendaraan " + (i+1)} name="kind" defaultValue={kind} placeholder="Mobil" />
          <Input aria-label={"Golongan SIM " + (i+1)} name="classes" defaultValue={classes.join(", ")} placeholder="A, B1" />
        </div>;
      })}
      <Button size="sm" type="button" variant="outline" onClick={() => setRows(rows + 1)}>Tambah jenis</Button>
    </fieldset>
    <label>Lokasi absensi<Select name="mode" value={mode} onChange={e => setMode(e.target.value)}>
      <option value="free">Bebas dengan GPS</option><option value="pool">Pool</option>
      <option value="combined">Masuk di pool, pulang bebas</option><option value="custom">Titik khusus</option>
    </Select></label>
    {mode !== "free" && <label>Radius (meter)<Input type="number" name="radius" min={1} placeholder="Ikuti kebijakan" defaultValue={rules.location.radius_meters ?? ""} /></label>}
    {mode === "custom" && <>
      <label>Lintang<Input required type="number" step="any" min={-90} max={90} name="latitude" defaultValue={rules.location.latitude ?? ""} /></label>
      <label>Bujur<Input required type="number" step="any" min={-180} max={180} name="longitude" defaultValue={rules.location.longitude ?? ""} /></label>
    </>}
    <label>Pola kerja<Select name="work_mode" defaultValue={rules.work_mode}>
      <option value="fixed">Shift tetap</option><option value="flexible">Fleksibel</option><option value="order">{outsourcing ? "Panggilan" : "Berdasarkan order"}</option>
    </Select></label>
    <label>Istirahat<Select name="break_mode" defaultValue={rules.break_mode}>
      <option value="manual">Manual</option><option value="automatic">Otomatis</option>
    </Select></label>
    {(Object.keys(numeric) as (keyof typeof numeric)[]).map(k => <label hidden={outsourcing && ["trip_minutes","max_distance_km"].includes(k)} key={k}>{numeric[k]}
      <Input required type="number" name={k} min={k === "overtime_minutes" || k === "automatic_break_minutes" ? 0 : 1} defaultValue={rules[k] ?? 0} /></label>)}
    {(Object.keys(switches) as (keyof typeof switches)[]).map(k => <label hidden={outsourcing && ["spontaneous","temporary"].includes(k)} key={k} className="grid-cols-[auto_1fr] items-center">
      <input type="checkbox" name={k} defaultChecked={rules[k]} />{switches[k]}</label>)}
  </div>;
}

function Photo({required = false}) {
  return <label className="sm:col-span-2">Foto {required ? "SIM" : "kendaraan (opsional)"} · maks. 2 MB
    <Input type="file" name="photo" required={required} accept="image/jpeg,image/png,image/webp" /></label>;
}
export async function upload(form: FormData) {
  const file = form.get("photo");
  if (!(file instanceof File) || !file.size) return null;
  if (file.size > 2 * 1024 * 1024) throw new Error("Ukuran foto melebihi 2 MB.");
  return new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(new Error("Foto tidak dapat dibaca."));
    reader.readAsDataURL(file);
  });
}

export function VehicleForm({data, item}: {data: Registry; item?: Vehicle}) {
  return <div className={grid}>
    <label>Nomor polisi<Input required name="plate" readOnly={!!item} defaultValue={item?.plate} /></label>
    <label>Jenis kendaraan<Select name="kind" required defaultValue={item?.kind}>
      {Object.keys(data.settings.accepted_classes).map(k => <option key={k}>{k}</option>)}</Select></label>
    <label>Merek<Input required name="brand" defaultValue={item?.brand} /></label>
    <label>Tipe<Input required name="model" defaultValue={item?.model} /></label>
    <label>Tahun<Input type="number" name="year" min={1900} max={2100} defaultValue={item?.year ?? ""} /></label>
    <label>Warna<Input name="color" defaultValue={item?.color ?? ""} /></label>
    <label>Penanggung jawab<Input name="responsible" maxLength={60} defaultValue={item?.responsible??""}/></label>
    <label>Kepemilikan<Select name="ownership" defaultValue={item?.ownership}>
      <option value="company">Perusahaan</option><option value="client">Klien</option>
      <option value="rental">Sewa</option><option value="private">Pribadi</option></Select></label>
    <label>Status<Select name="status" defaultValue={item?.status}>
      {["active","maintenance","inactive"].map(k => <option value={k} key={k}>{states[k]}</option>)}</Select></label>
    <label>Lokasi<Select name="office_id" defaultValue={item?.office_id ?? ""}><option value="">Tanpa lokasi</option>
      {data.offices.map(o => <option key={o.id} value={o.id}>{o.name}</option>)}</Select></label>
    <label>Klien<Select name="client_id" defaultValue={item?.client_id ?? ""}><option value="">Tanpa klien</option>
      {data.clients.map(o => <option key={o.id} value={o.id}>{o.name}</option>)}</Select></label>
    <Photo />
  </div>;
}

export function LicenseForm({data, driver}: {data: Registry; driver: Driver}) {
  return <div className={grid}>
    <label>Kategori<Select name="category" defaultValue={driver.category ?? undefined}>
      {data.settings.categories.map(c => <option key={c}>{c}</option>)}</Select></label>
    <label>Nomor SIM<Input required name="number" autoComplete="off" maxLength={64} /></label>
    <label>Golongan SIM<Input name="license_class" required defaultValue={driver.license_class ?? ""} /></label>
    <label>Berlaku hingga<Input required type="date" name="expires_on" defaultValue={driver.expires_on ?? ""} /></label>
    <Photo required />
  </div>;
}
