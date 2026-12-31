"use client";

import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import { Button } from "@/components/ui/button";

const limits = { attendance_days: ["Absensi di perangkat", 90], activity_days: ["Kegiatan lain di perangkat", 30], server_days: ["Foto di server", 90] } as const;
const switches = { organization: "Nama organisasi", accuracy: "Akurasi GPS", share: "Izinkan petugas membagikan foto absensi sendiri" };
type Policy = {logo: string | null} & Record<keyof typeof limits, number> & Record<keyof typeof switches, boolean>;
type Result = { policy: Policy; can_manage: boolean; name: string; attendance_limit: number };

export function PhotoPolicy() {
  const [draft, setDraft] = useState<Policy>();
  const query = useQuery({ queryKey: ["photo-policy"], queryFn: () => api.get<Result>("/photo-policy") });
  const save = useMutation({
    mutationFn: (body: Policy) => api.patch<Result>("/photo-policy", body),
    onSuccess: () => { void query.refetch(); setDraft(undefined); },
  });
  if (!query.data) return <p>{query.isError ? "Pengaturan tidak dapat dimuat." : "Memuat…"}</p>;
  const policy = draft ?? query.data.policy;
  return <form className="max-w-xl space-y-5 rounded-xl border bg-white p-5" onSubmit={e => { e.preventDefault(); if (draft) save.mutate(draft); }}>
    <h2 className="font-semibold">{query.data.name}</h2>
    <p className="text-sm text-slate-600">Nama petugas, waktu, nomor bukti dan koordinat yang tersedia selalu tercetak pada foto baru.</p>
    <fieldset disabled={!query.data.can_manage || save.isPending} className="space-y-4">
      {(Object.keys(switches) as (keyof typeof switches)[]).map(k => <label key={k} className="flex items-center gap-3"><input type="checkbox" checked={policy[k]} onChange={e => setDraft({...policy,[k]: e.target.checked})}/>{switches[k]}</label>)}
      <label className="block text-sm">Logo opsional (PNG statis, maksimal 256 × 256 piksel dan 75 KB)
        <input className="mt-2 block" type="file" accept="image/png" onChange={e => {
          const file = e.target.files?.[0];
          if (!file) return;
          e.target.setCustomValidity(file.size > 75000 ? "Ukuran logo melebihi 75 KB." : "");
          if (!e.target.reportValidity()) return;
          const reader = new FileReader();
          reader.onload = () => setDraft(previous => ({...(previous ?? policy), logo: String(reader.result).split(",")[1]}));
          reader.readAsDataURL(file);
        }} />
      </label>
      {policy.logo && <Button type="button" variant="outline" onClick={() => setDraft({...policy,logo:null})}>Hapus logo</Button>}
      <h3 className="font-medium">Masa simpan dalam hari</h3>
      {(Object.keys(limits) as (keyof typeof limits)[]).map(k => <label className="flex items-center justify-between" key={k}>{limits[k][0]}<input className="w-20 rounded border p-2" type="number" required min={1} max={limits[k][1]} value={policy[k] || ""} onChange={e => setDraft({...policy,[k]: Number(e.target.value)})}/></label>)}
      <p className="text-sm">Batas swafoto yang lebih singkat tetap berlaku (maksimal {query.data.attendance_limit} hari).</p>
      <Button disabled={!draft}>Simpan pengaturan</Button>
    </fieldset>
    <p role="status">{save.isError ? "Gagal menyimpan pengaturan." : save.isSuccess && !draft ? "Pengaturan tersimpan." : ""}</p>
  </form>;
}
