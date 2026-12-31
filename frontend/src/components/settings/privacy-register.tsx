"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useSession } from "@/hooks/use-session";
import { stepUp } from "@/lib/auth/passkeys";
import { api } from "@/lib/api/client";
import { Button } from "@/components/ui/button";

const kinds = { access: "Akses", correction: "Koreksi", deletion: "Penghapusan", incident: "Laporan insiden", consent: "Persetujuan umum", face_consent: "Persetujuan biometrik wajah", face_refusal: "Penolakan biometrik wajah", hold: "Penahanan" };
const states = { expired: "Kedaluwarsa", pending: "Menunggu pemeriksa", held: "Ditahan", released: "Dilepas", active: "Aktif", withdrawn: "Dicabut", open: "Terbuka", review: "Perlu pemeriksaan", closed: "Selesai", denied: "Ditolak" };
const labels = { confirm: "Sahkan", release: "Lepas penahanan", withdraw: "Cabut persetujuan", close: "Catat selesai", deny: "Tolak" };
type Action = keyof typeof labels;
type Entry = { id: string; kind: keyof typeof kinds; reference: string; state: keyof typeof states; version: number; independent: boolean; review_at?: string };
const actions: Partial<Record<Entry["state"], Action[]>> = {
  pending: ["confirm", "deny"], held: ["release"], active: ["withdraw"], open: ["close", "deny"], review: ["close", "deny"],
};
const path = "/privacy/cases";

export function PrivacyRegister() {
  const { session } = useSession();
  const cache = useQueryClient();
  const [offset, page] = useState(0);
  const [kind, choose] = useState("access");
  const query = useQuery({
    queryKey: ["privacy", session?.permissions.user_id, session?.permissions.organization_id, offset],
    queryFn: () => api.get<Entry[]>(path + "?offset=" + offset), retry: false, gcTime: 0,
  });
  const save = useMutation({
    mutationFn: async ({ url, body }: { url: string; body: Record<string, unknown> }) => {
      await stepUp();
      return api.post(url, body);
    },
    onSuccess: (_, input) => {
      if (input.url === path) page(0);
      void cache.invalidateQueries({ queryKey: ["privacy"] });
      void cache.invalidateQueries({ queryKey: ["photo-privacy"] });
    },
  });
  if (!query.data) return null;
  return <section className="my-4 max-w-2xl space-y-4 rounded-xl border p-5">
    <h2 className="font-semibold">Register privasi</h2>
    <p>Gunakan kode berkas resmi tanpa data pribadi. Pencabutan persetujuan wajah menghentikan pemakaian dan menjadwalkan penghapusan template jika tidak ditahan.</p>
    <form className="grid gap-3" onSubmit={event => {
      event.preventDefault();
      const form = event.currentTarget;
      const data = new FormData(form);
      const review_at = (kind === "hold" || kind === "face_consent") ? new Date(String(data.get("review"))).toISOString() : null;
      save.mutate({ url: path, body: { kind, employee_number: data.get("number"), reference: data.get("reference"), review_at } },
        { onSuccess: () => { form.reset(); choose("access"); } });
    }}>
      <label>Jenis <select className="rounded border p-2" value={kind} onChange={e => choose(e.target.value)}>
        {Object.entries(kinds).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
      </select></label>
      <input className="rounded border p-2" required name="number" aria-label="Nomor karyawan" placeholder="Nomor karyawan" maxLength={50} />
      <input className="rounded border p-2" required name="reference" aria-label="Kode berkas" placeholder="Kode berkas, contoh REF-123" pattern="[A-Z][A-Z0-9\-]{4,39}" />
      {kind === "face_refusal" && <p>Penolakan menghentikan verifikasi wajah. Siapkan absensi alternatif bersama supervisor.</p>}
      {kind === "face_consent" && <label>Catat hanya setelah karyawan menyetujui pendaftaran dan verifikasi wajah untuk absensi. Berlaku sampai (waktu lokal)
        <input type="datetime-local" name="review" required /></label>}
      {kind === "hold" && <label>Penahanan langsung berlaku untuk bukti karyawan. Jadwal tinjauan (waktu lokal)
        <input type="datetime-local" name="review" required /></label>}
      <Button disabled={save.isPending}>Catat perkara</Button>
    </form>
    {save.isError && <p role="alert">Gagal menyimpan. Periksa kode, penahanan dan versi terbaru.</p>}
    {save.isSuccess && <p role="status">Perubahan tercatat.</p>}
    {query.data.map(row => <article key={row.id} className="space-y-2 border-t pt-3">
      <p>{row.reference} · {kinds[row.kind]} · {states[row.state]}</p>
      {row.review_at && <p>{row.kind === "face_consent" ? "Berlaku sampai" : "Tinjau pada"} {new Date(row.review_at).toLocaleString("id-ID")}</p>}
      {row.kind === "hold" && !row.independent ? null : actions[row.state]?.map(action =>
        <Button key={action} className="mr-2" variant="outline" disabled={save.isPending} onClick={() => {
          if (window.confirm(labels[action] + " · " + row.reference + "?"))
            save.mutate({ url: path + "/" + row.id, body: { version: row.version, action } });
        }}>{labels[action]}</Button>)}
    </article>)}
    {offset > 0 && <Button onClick={() => page(offset - 50)}>Sebelumnya</Button>}
    {query.data.length === 50 && <Button onClick={() => page(offset + 50)}>Berikutnya</Button>}
  </section>;
}
