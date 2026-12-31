"use client";

import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { OfficePicker } from "@/components/shared/entity-pickers";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api/client";
import type { Employee } from "@/lib/api/types";

import { grants, type Grant } from "./employment-review";

type Site = { id: string; name: string; primary: boolean };
type Impact = {
  from: Site; to: string; timezone: string; manager: string | null;
  policies: string[]; duties: string[]; patterns: string[]; daily: string[]; replacement: number; bko: number;
  open: number; pending: number; old_grants: string[]; access_before: Grant[]; access_after: Grant[];
};
const labels = { applied: "Berlaku", scheduled: "Terjadwal", cancelled: "Dibatalkan", review: "Perlu tinjauan ulang" };
type Change = {
  id: string; state: keyof typeof labels; kind: string; effective_at: string; effective_until?: string | null;
  locations: Site[]; target?: string; timezone?: string;
};

export function PlacementHistory({ employee, scope }: { employee: Employee; scope: string }) {
  const path = "employees/" + employee.id + "/placements";
  const cache = useQueryClient();
  const [target, select] = useState("");
  const [date, setDate] = useState("");
  const [impact, show] = useState<Impact>();
  const history = useQuery({
    queryKey: ["placements", employee.id, scope],
    queryFn: () => api.get<Change[]>(path),
    retry: false,
    refetchInterval: query => query.state.data?.some(item => item.state === "scheduled") ? 30000 : false,
  });
  const pending = history.data?.some(item => item.state === "scheduled");
  const latest = history.data?.find(item => item.state === "applied")?.id;
  const previous = useRef<string | undefined>(undefined);
  useEffect(() => {
    if (!latest) return;
    if (previous.current && previous.current !== latest) {
      void cache.invalidateQueries({ queryKey: ["employee", employee.id] });
      void cache.invalidateQueries({ queryKey: ["employee-offices", employee.id] });
      void cache.invalidateQueries({ queryKey: ["employment", employee.id] });
      void cache.invalidateQueries({ queryKey: ["employee-account", employee.id] });
      void cache.invalidateQueries({ queryKey: ["employees"] });
    }
    previous.current = latest;
  }, [latest, cache, employee.id]);
  const action = useMutation({
    mutationFn: async ({ cancel, preview }: { cancel?: string; preview?: Impact }) => {
      if (cancel) { await api.delete(path + "/" + cancel); return; }
      const body = { office_id: target, effective_on: date };
      if (!preview) return api.post<Impact>(path, body);
      await api.post(path, { ...body, preview });
    },
    onSuccess: result => {
      show(result);
      if (result) return;
      select("");
      setDate("");
      for (const key of ["placements", "employee", "employee-offices", "employment", "employee-account"]) {
        void cache.invalidateQueries({ queryKey: [key, employee.id] });
      }
      void cache.invalidateQueries({ queryKey: ["employees"] });
    },
    onError: () => { show(undefined); void history.refetch(); },
  });

  return <Card className="mb-4">
    <CardHeader><CardTitle>Mutasi lokasi utama</CardTitle></CardHeader>
    <CardContent className="space-y-4 text-sm">
      <p>Mutasi mengakhiri penempatan utama lama. Lokasi tambahan lain tetap berlaku. Peran khusus lokasi lama dicabut. Tinjau jadwal dan atasan secara terpisah.</p>
      {history.isError ? <div role="alert">Riwayat gagal dimuat. <Button variant="outline" onClick={() => void history.refetch()}>Coba lagi</Button></div>
        : history.isPending ? <p>Memuat riwayat…</p> : !pending && <>
          <div className="grid items-end gap-3 md:grid-cols-2">
            <div className="min-w-0 space-y-1"><p>Lokasi tujuan</p>
              <OfficePicker value={target} onChange={id => { select(id); show(undefined); }}
                params={{ organization_id: employee.organization_id, status: "active" }}
                disabled={action.isPending} ariaLabel="Lokasi tujuan mutasi" placeholder="Pilih lokasi aktif" />
            </div>
            <label>Tanggal efektif
              <input className="mt-1 block w-full rounded-md border p-2" type="date" value={date} disabled={action.isPending}
                onChange={event => { setDate(event.target.value); show(undefined); }} />
            </label>
          </div>
          {!impact ? <Button disabled={!target || !date || action.isPending} onClick={() => action.mutate({})}>Periksa dampak</Button>
            : <section className="space-y-2 rounded-lg border p-4">
              <p className="font-semibold">{impact.from.name} → {impact.to} · {date} ({impact.timezone})</p>
              <p>Penugasan pola dan shift {impact.patterns.length} · Jadwal harian {impact.daily.length}</p>
              <p>Jadwal mendatang {impact.duties.length} · BKO {impact.bko} · Tinjau pengganti {impact.replacement}</p>
              <p>Sebelum · {grants(impact.access_before)}</p><p>Sesudah · {grants(impact.access_after)}</p>
              <p>Kehadiran terbuka {impact.open} · Menunggu tinjauan {impact.pending} · Hak akses lokasi lama {impact.old_grants.length}</p>
              <p>Atasan saat ini · {impact.manager ?? "Belum ditetapkan"}</p>
              <p>Kebijakan tujuan · {impact.policies.join(", ") || "Periksa kebijakan bawaan"}</p>
              <p>Untuk hari ini perubahan langsung berlaku. Tanggal berikutnya berlaku mulai tengah malam organisasi.</p>
              <Button disabled={action.isPending} onClick={() => action.mutate({ preview: impact })}>Konfirmasi mutasi</Button>
            </section>}
        </>}
      {action.isError && <p role="alert">{action.error.message}</p>}
      <h3 className="font-medium">Riwayat penempatan</h3>
      {history.data?.length === 0 && <p>Belum ada riwayat lokasi.</p>}
      {history.data?.map(item => <div key={item.id} className="space-y-1 border-t pt-3">
        <p className="font-medium">{labels[item.state]} · {new Date(item.effective_at).toLocaleString("id-ID", { timeZone: item.timezone || undefined })} {item.timezone}</p>
        {item.state === "applied" && <p>{item.effective_until
          ? "Berakhir saat " + new Date(item.effective_until).toLocaleString("id-ID", { timeZone: item.timezone || undefined })
          : "Periode berjalan"}</p>}
        <p>{item.locations.length ? item.locations.map(site => site.name + (site.primary ? " (utama)" : "")).join(", ") : item.target ?? "Tanpa lokasi"}</p>
        {item.state === "scheduled" && <Button variant="outline" disabled={action.isPending} onClick={() => {
          if (window.confirm("Batalkan mutasi terjadwal ini?")) action.mutate({ cancel: item.id });
        }}>Batalkan mutasi</Button>}
      </div>)}
    </CardContent>
  </Card>;
}
