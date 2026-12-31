import Link from "next/link";
import { useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Button } from "@/components/ui/button";
import type { Registry } from "../forms";

type Directory = {
  contracts: { id: string; client: string; name: string; start: string; end: string | null }[];
  history: {
    id: string;
    employee_id: string;
    client_id: string;
    contract_ids: string[];
    start_date: string;
    end_date: string | null;
    reserve: boolean;
    applied_at: string | null;
    terms: { work_mode: string; location: { mode: string } };
  }[];
  unlinked?: { id: string; email: string }[];
  members: { id: string; client: string; name: string; email: string; role: string; delegation?:{start:string; end:string} }[];
};
const grid = "grid gap-4 sm:grid-cols-2 lg:grid-cols-3 [&_label]:grid [&_label]:gap-1.5";
const choices = {
  fixed: "Shift tetap",
  flexible: "Fleksibel",
  order: "Panggilan",
  free: "Bebas GPS",
  pool: "Pool",
  combined: "Kombinasi",
  custom: "Lokasi khusus",
} as Record<string, string>;

export default function Placements({ root, registry }: { root: string; registry: Registry }) {
  const [driverId, setDriverId] = useState("");
  const driver = registry.drivers.find((person) => person.id === driverId);
  const [start, setStart] = useState(registry.today);
  const [client, setClient] = useState("");
  const [mode, setMode] = useState("free");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const url = root + "/placements";
  const query = useQuery({ queryKey: [url], queryFn: () => api.get<Directory>(url), gcTime: 0 });
  const data = query.data;
  async function save(task: () => Promise<unknown>) {
    if (busy) return;
    setBusy(true);
    setNotice("");
    try {
      await task();
      await query.refetch();
      setNotice("Perubahan tersimpan.");
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Gagal menyimpan perubahan.");
    } finally {
      setBusy(false);
    }
  }
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const contract_ids = f.getAll("contracts");
    if (!contract_ids.length) {
      setNotice("Pilih lokasi penempatan.");
      return;
    }
    void save(() =>
      api.post(url, {
        employee_id: f.get("driver"),
        contract_ids,
        start_date: f.get("start"),
        end_date: f.get("end") || null,
        reserve: f.has("reserve"),
        work_mode: f.get("work"),
        location: {
          mode,
          radius_meters: Number(f.get("radius")) || null,
          ...(mode === "custom" ? { latitude: Number(f.get("lat")), longitude: Number(f.get("lng")) } : {}),
        },
      }),
    );
  }
  if (!data) return <p role="status">{query.error?.message ?? "Memuat penempatan…"}</p>;
  return (
    <div className="space-y-6 text-sm">
      <form onSubmit={submit} className="space-y-4 rounded-xl border bg-card p-5">
        <h2 className="text-base font-semibold">Penempatan baru atau mutasi</h2>
        <p>
          Akhiri penempatan lama sebelum tanggal mulai mutasi. Pilih lokasi yang terdaftar pada profil
          pengemudi.
        </p>
        <div className={grid}>
          <label>
            Pengemudi
            <Select name="driver" value={driverId} onChange={(e) => setDriverId(e.target.value)} required>
              <option value="">Pilih pengemudi</option>
              {registry.drivers.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.full_name} · {d.employee_number}
                </option>
              ))}
            </Select>
          </label>
          <label>
            Klien
            <Select value={client} required onChange={(e) => setClient(e.target.value)}>
              <option value="">Pilih klien</option>
              {registry.clients.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </Select>
          </label>
          <label>
            Pola kerja
            <Select name="work">
              {["fixed", "flexible", "order"].map((k) => (
                <option key={k} value={k}>
                  {choices[k]}
                </option>
              ))}
            </Select>
          </label>
          <label>
            Mulai
            <Input name="start" type="date" required min={registry.today} value={start} onChange={(e) => setStart(e.target.value)} />
          </label>
          <label>
            Berakhir (opsional)
            <Input name="end" type="date" min={registry.today} />
          </label>
          <label>
            Lokasi absensi
            <Select value={mode} onChange={(e) => setMode(e.target.value)}>
              {["free", "pool", "combined", "custom"].map((k) => (
                <option key={k} value={k}>
                  {choices[k]}
                </option>
              ))}
            </Select>
          </label>
          {mode !== "free" && (
            <label>
              Radius (meter)
              <Input name="radius" type="number" min={1} />
            </label>
          )}
          {mode === "custom" && (
            <>
              <label>
                Lintang
                <Input name="lat" type="number" step="any" min={-90} max={90} required />
              </label>
              <label>
                Bujur
                <Input name="lng" type="number" step="any" min={-180} max={180} required />
              </label>
            </>
          )}
        </div>
        {driver && (
          <div className="flex flex-wrap items-center gap-x-5 gap-y-2 rounded-md bg-muted p-3" aria-live="polite">
            <span>Kategori · {driver.category ?? "Belum tercatat"}</span>
            {driver.expires_on && driver.license_class ? (
              <span>SIM {driver.license_class} · Berlaku hingga {driver.expires_on}</span>
            ) : <span className="text-amber-800">Data SIM belum lengkap</span>}
            {driver.expires_on && driver.expires_on < start && (
              <span className="text-red-700">SIM kedaluwarsa pada tanggal mulai penempatan.</span>
            )}
            <Link className="font-medium text-primary underline" href={`/employees/${driver.id}?tab=assignments`}>
              Lokasi kerja pengemudi
            </Link>
          </div>
        )}
        {client && (
          <fieldset className="space-y-2">
            <legend className="font-medium">Lokasi dan masa kontrak</legend>
            {data.contracts
              .filter((c) => c.client === client)
              .map((c) => (
                <label className="block" key={c.id}>
                  <input type="checkbox" name="contracts" value={c.id} /> {c.name} · {c.start} –{" "}
                  {c.end ?? "tanpa batas"}
                </label>
              ))}
            {!data.contracts.some((c) => c.client === client) && (
              <p>Tambahkan kontrak Driver di Lokasi operasional.</p>
            )}
          </fieldset>
        )}
        <div className="flex flex-wrap items-center gap-5">
          {!registry.outsourcing && <label><input type="checkbox" name="reserve" /> Driver cadangan</label>}
          <Button disabled={busy}>Setujui penempatan</Button>
        </div>
      </form>
      {notice && (
        <p role="status" className="sticky top-2 z-10 rounded-lg border bg-card p-3">
          {notice}
        </p>
      )}
      <section className="divide-y">
        <h2 className="pb-3 text-base font-semibold">Riwayat dan jadwal penempatan</h2>
        {!data.history.length && <p className="py-3">Belum ada penempatan.</p>}
        {data.history.map((p) => (
          <div key={p.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
            <div>
              <strong>
                {registry.drivers.find((d) => d.id === p.employee_id)?.full_name ?? "Driver nonaktif"}{" "}
                {p.reserve ? "(cadangan)" : ""}
              </strong>
              <p>
                {p.contract_ids
                  .map((id) => data.contracts.find((c) => c.id === id)?.name ?? "Kontrak nonaktif")
                  .join(", ")}
              </p>
              <p className="text-muted-foreground">
                {p.start_date} – {p.end_date ?? "tanpa batas"} · {choices[p.terms.work_mode]} ·{" "}
                {choices[p.terms.location.mode]} ·{" "}
                {p.end_date && p.end_date < registry.today ? "Berakhir" : p.applied_at ? "Aktif" : "Menunggu"}
              </p>
            </div>
            {(!p.end_date || p.end_date > registry.today) && (
              <form
                className="flex gap-2"
                onSubmit={(e) => {
                  e.preventDefault();
                  const end = new FormData(e.currentTarget).get("end");
                  void save(() => api.put(url + "/" + p.id + "/end?end_date=" + end));
                }}
              >
                <Input
                  name="end"
                  aria-label="Akhir penempatan"
                  type="date"
                  min={p.start_date > registry.today ? p.start_date : registry.today}
                  max={p.end_date ?? undefined}
                  required
                />
                <Button variant="outline" disabled={busy}>
                  Tetapkan akhir
                </Button>
              </form>
            )}
          </div>
        ))}
      </section>
      <section className="divide-y">
        <h2 className="pb-3 text-base font-semibold">Hak akses PIC klien</h2>
        {!!data.unlinked?.length && (
          <form
            className="flex flex-wrap items-end gap-3 py-3"
            onSubmit={(e) => {
              e.preventDefault();
              const f = new FormData(e.currentTarget);
              void save(() =>
                api.put(
                  root + "/clients/" + f.get("client") + "/members/" + f.get("account") + "?role=viewer",
                ),
              );
            }}
          >
            <label>
              Akun Viewer
              <Select required name="account">
                <option value="">Pilih akun</option>
                {data.unlinked.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.email}
                  </option>
                ))}
              </Select>
            </label>
            <label>
              Klien
              <Select required name="client">
                <option value="">Pilih klien</option>
                {registry.clients
                  .filter((c) => data.contracts.some((t) => t.client === c.id))
                  .map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
              </Select>
            </label>
            <Button disabled={busy}>Hubungkan ke Portal Klien</Button>
            <p className="w-full text-muted-foreground">
              Akun akan mendapat akses Viewer untuk seluruh layanan klien sesuai cakupan lokasinya.
            </p>
          </form>
        )}
        {!data.members.length && <p className="py-3">Hubungkan akun Viewer dengan klien terlebih dahulu.</p>}
        {data.members.map((m) => (
          <form
            key={m.id}
            className="flex flex-wrap items-center gap-3 py-3"
            onSubmit={(e) => {
              e.preventDefault();
              const form = new FormData(e.currentTarget);
              const params = new URLSearchParams({role:String(form.get("role"))});
              for (const field of ["delegate_from","delegate_until"]) {
                if (form.get(field)) params.set(field,String(form.get(field)));
              }
              void save(() => api.put(root + "/clients/" + m.client + "/members/" + m.id + "?" + params));
            }}
          >
            <span className="mr-auto break-all">
              {m.name} · {m.email}
            </span>
            <Select className="w-auto" name="role" aria-label={"Peran " + m.email} defaultValue={m.role}>
              <option value="viewer">Viewer</option>
              <option value="operations">PIC Operasional</option>
              <option value="main">PIC Utama</option>
            </Select>
            {registry.outsourcing && <>
              <label>Delegasi PIC Utama mulai<Input name="delegate_from" type="date" defaultValue={m.delegation?.start}/></label>
              <label>Sampai<Input name="delegate_until" type="date" defaultValue={m.delegation?.end}/></label>
            </>}
            <Button variant="outline" disabled={busy}>
              Simpan peran
            </Button>
          </form>
        ))}
      </section>
    </div>
  );
}
