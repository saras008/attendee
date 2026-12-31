import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

type Candidate = { id: string; employee_number: string; full_name: string; effective_date: string | null };
type Preview = { count: number; currently_busy: string[]; effective_date: string };

export function Transfers({root, today, saved}: {root: string; today: string; saved: () => Promise<unknown>}) {
  const candidates = useQuery({queryKey:["driver-transfer",root], gcTime:0, refetchOnWindowFocus:false,
    queryFn:() => api.get<Candidate[]>(root + "/transfers")});
  const [ids, setIds] = useState<string[]>([]);
  const [date, setDate] = useState(today);
  const [search, setSearch] = useState("");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [pending, setPending] = useState(false);
  const [feedback, setFeedback] = useState("");

  async function submit() {
    if (pending || !ids.length) return;
    setPending(true); setFeedback("");
    try {
      const result = await api.post<Preview>(root + "/transfers", {
        employee_ids: ids, effective_date:date, confirm:!!preview,
      });
      if (!preview) setPreview(result);
      else {
        setPreview(null); setIds([]);
        setFeedback("Perpindahan " + result.count + " karyawan telah dicatat.");
        await Promise.all([candidates.refetch(), saved()]);
      }
    } catch (e) {
      setPreview(null);
      setFeedback(e instanceof Error ? e.message : "Perpindahan gagal.");
    } finally { setPending(false); }
  }

  if (candidates.isError) return <p role="alert">Gagal memuat karyawan. <button onClick={() => candidates.refetch()}>Coba lagi</button></p>;
  if (!candidates.data) return <p>Memuat karyawan Manpower…</p>;
  const people = candidates.data.filter(c => preview ? ids.includes(c.id) :
    (c.full_name + " " + c.employee_number).toLowerCase().includes(search.trim().toLowerCase()));
  return <div className="space-y-4 text-sm">
    <p>Pilih karyawan Manpower. Penugasan yang sedang berjalan tetap memakai layanan lama sampai selesai.</p>
    <div className="flex flex-wrap items-end gap-3">
      {!preview && <Input type="search" className="max-w-sm" aria-label="Cari karyawan Manpower"
        placeholder="Cari nama atau nomor karyawan" value={search} onChange={e => setSearch(e.target.value)} />}
      <label>Tanggal efektif<Input type="date" min={today} value={date} disabled={!!preview || pending}
        onChange={e => {setDate(e.target.value); setFeedback("");}} /></label>
    </div>
    <div className="max-h-96 divide-y overflow-y-auto rounded-lg border bg-white">
      {people.map(c => <label key={c.id} className="flex flex-wrap items-center gap-3 p-3">
        {!preview && <input type="checkbox" checked={ids.includes(c.id)}
          disabled={!!c.effective_date || pending || (ids.length >= 500 && !ids.includes(c.id))}
          onChange={e => {setIds(e.target.checked ? [...ids, c.id] : ids.filter(id => id !== c.id)); setFeedback("");}} />}
        <span>{c.full_name} · {c.employee_number}</span>
        {c.effective_date && <span className="ml-auto text-slate-600">Terjadwal {c.effective_date}</span>}
        {preview?.currently_busy.includes(c.id) && <span className="ml-auto text-amber-800">Masih bertugas</span>}
      </label>)}
      {!people.length && <p className="p-4">Tidak ada karyawan Manpower yang cocok.</p>}
    </div>
    {feedback && <p role="status">{feedback}</p>}
    {preview && <p>Periksa {preview.count} karyawan untuk tanggal {preview.effective_date}. Sistem akan memeriksa kembali status tugas saat menerapkan perpindahan.</p>}
    <div className="flex flex-wrap gap-2">
      {preview && <Button disabled={pending} variant="outline" onClick={() => setPreview(null)}>Ubah pilihan</Button>}
      <Button disabled={!ids.length || pending || !date || date < today} onClick={() => void submit()}>
        {preview ? "Konfirmasi perpindahan" : "Pratinjau perpindahan (" + ids.length + ")"}
      </Button>
    </div>
  </div>;
}
