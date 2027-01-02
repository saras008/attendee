import { useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";

type Policy = {
  consecutive_days?:number|null; normal_minutes:number; max_minutes:number; break_mode:string; break_minutes:number;
  settlement_days:number; rate?:number; overtime_rate?:number;
  supervisor?: string; positions: number; classes: string[]; effective: string; activity: boolean;
  replacement: boolean; bko_approval?:boolean; cutoff: number;
};
type Site = {
  metrics?: { vacant:number; scheduled:number; present:number; on_leave:number;
    replacement_needed:number; ending_in_30_days:number; awaiting_pic:number } | null;
  supervisors: Record<string,string>; id: string; name: string; filled: number; terms: Policy | null;
  latest: Policy | null; version: number; start: string; end: string | null;
};
type Preview = {
  can_activate: boolean; enabled: boolean; unique_drivers:number; unplaced:number; today: string; contracts: Site[]; blockers: string[];
};

export default function Outsourcing({root, reload}: {root: string; reload: () => void}) {
  const path = root + "/outsourcing";
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const {data, error, refetch} = useQuery({
    queryKey: ["driver-outsourcing", root], queryFn: ({signal}) => api.get<Preview>(path, {signal}), gcTime: 0, refetchInterval: 60000,
  });
  async function update(site?: Site, event?: FormEvent<HTMLFormElement>) {
    event?.preventDefault();
    if (busy) return;
    const form = event && new FormData(event.currentTarget);
    setBusy(true);
    setMessage("");
    try {
      if (site && form) {
        if (!window.confirm("Terapkan kebijakan untuk " + site.name + " mulai " + form.get("effective") + "? " + site.filled + " driver ditempatkan saat ini.")) return;
        await api.put(path + "/contracts/" + site.id, {
          consecutive_days:form.get("consecutive_days") ? Number(form.get("consecutive_days")) : null,
          normal_minutes:Number(form.get("normal_minutes")), max_minutes:Number(form.get("max_minutes")),
          break_mode:form.get("break_mode"),break_minutes:Number(form.get("break_minutes")),
          settlement_days:Number(form.get("settlement_days")),
          rate:form.get("rate") ? Number(form.get("rate")) : null,
          overtime_rate:form.get("overtime_rate") ? Number(form.get("overtime_rate")) : null,
          supervisor: form.get("supervisor") || null, effective: form.get("effective"), positions: Number(form.get("positions")),
          classes: String(form.get("classes")).split(",").map(s => s.trim()),
          cutoff: Number(form.get("cutoff")), reason: form.get("reason"),
          activity: form.has("activity"), replacement: form.has("replacement"), bko_approval:form.has("bko_approval"), version: site.version,
        });
        setMessage("Versi kebijakan disimpan.");
      } else if (window.confirm("Aktifkan outsourcing untuk organisasi ini? Order, perjalanan, dan kendaraan akan dinonaktifkan. Riwayat dipertahankan.")) {
        await api.put(path);
        reload();
      }
      await refetch();
    } catch (e) {
      setMessage(e instanceof Error ? e.message : "Perubahan gagal.");
    } finally {
      setBusy(false);
    }
  }
  if (!data || error) return <p role="status">{error?.message ?? "Memeriksa kontrak…"}</p>;
  return <section className="space-y-4">
    <h2 className="font-semibold">{data.enabled ? "Driver outsourcing" : "Persiapan outsourcing"}</h2>
    <p>{data.unique_drivers} driver unik ditempatkan · {data.unplaced} belum ditempatkan</p>
    {message && <p role="status">{message}</p>}
    {data.contracts.map(site => {
      const rule = site.latest;
      const min = [data.today, site.start, rule?.effective ?? ""].sort().at(-1);
      return <details key={site.id + site.version} className="rounded-xl border bg-card p-4">
        <summary className="cursor-pointer font-medium">{site.name}
          <span className="block pt-1 text-sm font-normal text-muted-foreground">
            {site.start > data.today ? "Kontrak mendatang" : site.filled + " ditempatkan"} · {site.terms ?
              site.terms.positions + " dibutuhkan" + (site.start > data.today ? "" :
                " · " + (site.metrics?.vacant ?? Math.max(0, site.terms.positions-site.filled)) + " posisi kosong") :
              "Kebijakan belum berlaku"}
          </span>
          {data.enabled && <span className="block pt-1 text-sm font-normal">
            {site.metrics ? [
              data.today, site.metrics.scheduled + " terjadwal", site.metrics.present + " hadir",
              site.metrics.on_leave + " izin", site.metrics.replacement_needed + " perlu pengganti",
              site.metrics.ending_in_30_days + " posisi berakhir dalam 30 hari",
              site.metrics.awaiting_pic + " lembur menunggu PIC",
            ].join(" · ") : "Indikator harian belum tersedia"}
          </span>}
        </summary>
        <form onSubmit={e => update(site, e)} className="mt-4 grid gap-4 sm:grid-cols-2">
          <label className="sm:col-span-2">Supervisor kontrak
            <select className="block w-full rounded border p-2" name="supervisor" required defaultValue={rule?.supervisor ?? ""}>
              <option value="">Pilih supervisor kontrak</option>
              {Object.entries(site.supervisors).map(([id,name]) => <option key={id} value={id}>{name}</option>)}
            </select>
          </label>
          <label>Berlaku mulai<Input type="date" required name="effective" min={min} max={site.end ?? undefined} defaultValue={min}/></label>
          <label>Kebutuhan personel<Input type="number" name="positions" required min={1} defaultValue={rule?.positions}/></label>
          <label>Golongan SIM yang diterima<Input name="classes" required placeholder="A, B1" defaultValue={rule?.classes.join(", ")}/></label>
          <label>Tanggal cutoff (31 untuk akhir bulan)<Input type="number" name="cutoff" min={1} max={31} required defaultValue={rule?.cutoff ?? 31}/></label>
          <label><input name="activity" type="checkbox" defaultChecked={rule?.activity ?? true}/> Catat aktivitas bertugas</label>
          <label><input name="bko_approval" type="checkbox" defaultChecked={rule?.bko_approval}/> BKO perlu persetujuan PIC Utama</label>
          <label><input name="replacement" type="checkbox" defaultChecked={rule?.replacement}/> Wajib pengganti</label>
          <label>Kerja normal (menit)<Input name="normal_minutes" type="number" min={1} max={1440} required defaultValue={rule?.normal_minutes ?? 480}/></label>
          <label>Peringatan hari kerja beruntun (opsional)<Input name="consecutive_days" type="number" min={2} max={31} placeholder="Nonaktif" defaultValue={rule?.consecutive_days ?? ""}/></label>
          <label>Peringatan durasi kerja (menit)<Input name="max_minutes" type="number" min={1} max={1440} required defaultValue={rule?.max_minutes ?? 720}/></label>
          <label>Istirahat<select className="block w-full rounded border p-2" name="break_mode" defaultValue={rule?.break_mode ?? "manual"}><option value="manual">Manual</option><option value="automatic">Otomatis</option></select></label>
          <label>Jeda otomatis jika tidak diatur shift (menit)<Input type="number" name="break_minutes" min={0} max={1440} defaultValue={rule?.break_minutes ?? 0}/></label>
          <label>Penyelesaian setelah kontrak (hari)<Input name="settlement_days" type="number" min={0} max={365} required defaultValue={rule?.settlement_days ?? 30}/></label>
          <p className="sm:col-span-2">Estimasi jasa per jam bersifat opsional. Kosongkan kedua tarif bila skema kontrak berbeda.</p>
          <label>Tarif reguler (Rp/jam)<Input name="rate" type="number" min={0} defaultValue={rule?.rate ?? ""}/></label>
          <label>Tarif lembur (Rp/jam)<Input name="overtime_rate" type="number" min={0} defaultValue={rule?.overtime_rate ?? ""}/></label>
          <label>Alasan perubahan<Input name="reason" required minLength={3} maxLength={300}/></label>
          <Button className="self-end" disabled={busy}>Simpan kebijakan</Button>
        </form>
      </details>;
    })}
    {!data.enabled && <>
      {data.blockers.map(item => <p key={item}>{item}</p>)}
      {data.can_activate && <Button disabled={busy || !!data.blockers.length} onClick={() => update()}>Aktifkan outsourcing</Button>}
    </>}
  </section>;
}
