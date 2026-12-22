"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { OfficePicker } from "@/components/shared/entity-pickers";
import { Alert } from "@/components/ui/feedback";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { api } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";

type Item = { code: string; label: string };
type Area = { code: string; name: string; checklist_items: Item[]; contract_required_codes?: string[] };
type Version = { version: number; items: Area[] };
type Row = { code: string; name: string; status: string; reason: string | null; required_codes: string[] };
type Rollout = { id: string; template_name: string; version: number; status: string; effective_date: string; rows: Row[] };
type Preview = { preview_token: string; scheduled: boolean; sites: { office_id: string; office_name: string; rows: Row[] }[] };
const labels: Record<string, string> = {
  add: "Tambah", adopt: "Adopsi", update: "Perbarui", review: "Perlu tinjauan",
  scheduled: "Terjadwal", blocked: "Perlu pratinjau ulang", active: "Berlaku",
};
const base = endpoints.cleaning;

function Plan({ rows }: { rows: Row[] }) {
  return <ul className="mt-2 max-h-64 space-y-1 overflow-auto text-sm">{rows.map((row) =>
    <li key={row.code}>{row.name} · {labels[row.status]}{row.reason && ` · ${row.reason}`}
      {row.required_codes.length > 0 && ` · Wajib kontrak: ${row.required_codes.join(", ")}`}</li>
  )}</ul>;
}

export function StandardManagement({ initialOffice, canPublish }: { initialOffice: string; canPublish: boolean }) {
  const cache = useQueryClient();
  const [office, setOffice] = useState(initialOffice);
  const [template, setTemplate] = useState("");
  const [version, setVersion] = useState("");
  const [required, setRequired] = useState<Record<string, boolean>>({});
  const [date, setDate] = useState("");
  const [targets, setTargets] = useState<{ id: string; name: string }[]>([]);
  const [preview, setPreview] = useState<Preview>();
  const versionsPath = `${base.templates}/${template}/versions`;
  const catalog = useQuery({
    queryKey: ["cleaning", "templates", office], enabled: canPublish && !!office,
    queryFn: () => api.get<{ id: string; name: string }[]>(base.templates, { params: { office_id: office } }),
  });
  const versions = useQuery({
    queryKey: ["cleaning", "versions", template], enabled: canPublish && !!template,
    queryFn: () => api.get<{ current_version: number; versions: Version[] }>(versionsPath),
  });
  const areas = useQuery({
    queryKey: ["cleaning", "standard-source", office], enabled: canPublish && !!office && !!template,
    queryFn: () => api.get<Area[]>(base.areas, { params: { office_id: office } }),
  });
  const rollouts = useQuery({
    queryKey: ["cleaning", "site-standards", office], enabled: !!office,
    queryFn: () => api.get<Rollout[]>(`${base.standards}/site`, { params: { office_id: office } }),
  });
  const latest = versions.data?.versions.find((row) => row.version === versions.data?.current_version);
  const candidates = (areas.data ?? []).flatMap((area) => (area.checklist_items ?? []).map((item) => ({
    area, item, key: JSON.stringify([area.code, item.code]),
    inherited: latest?.items.find((row) => row.code === area.code)?.contract_required_codes?.includes(item.code) ?? false,
  })));
  const addSite = useMutation({
    mutationFn: (id: string) => api.get<{ id: string; name: string }>(endpoints.offices.detail(id)),
    onSuccess: (site) => {
      setTargets((current) => current.some((row) => row.id === site.id) ? current : [...current, site]);
      setPreview(undefined);
    },
  });
  const publish = useMutation({
    mutationFn: () => api.post<Version>(versionsPath, {
      source_office_id: office, expected_version: latest?.version,
      required_items: candidates.filter(({ key, inherited }) => required[key] ?? inherited)
        .map(({ area, item }) => ({ area_code: area.code, item_code: item.code })),
    }),
    onSuccess: async (row) => {
      setVersion(String(row.version)); setPreview(undefined); setRequired({});
      await cache.invalidateQueries({ queryKey: ["cleaning"] });
    },
  });
  const schedule = useMutation({
    mutationFn: (token?: string) => api.post<Preview>(`${base.standards}/schedule`, {
      template_id: template, version: Number(version), effective_date: date,
      office_ids: targets.map((site) => site.id), preview_token: token,
    }),
    onSuccess: async (result) => {
      setPreview(result);
      if (result.scheduled) await cache.invalidateQueries({ queryKey: ["cleaning"] });
    },
    onError: () => setPreview(undefined),
  });
  const busy = publish.isPending || schedule.isPending || addSite.isPending;
  const error = rollouts.error || catalog.error || versions.error || areas.error || publish.error || schedule.error || addSite.error;
  return <Card className="gap-4 p-4">
    <div><h2 className="font-semibold">Standar checklist & versi</h2>
      <p className="text-sm text-muted-foreground">Tinjau standar dan dampak penerapan pada site.</p></div>
    <OfficePicker ariaLabel="Site standar checklist" placeholder="Pilih site" value={office} disabled={busy} onChange={(id) => {
      setOffice(id); setTemplate(""); setVersion(""); setRequired({}); setTargets([]); setPreview(undefined);
    }} />
    {error && <Alert variant="destructive">{error.message}</Alert>}
    {office && rollouts.isPending && <p role="status">Memuat standar site…</p>}
    {rollouts.isSuccess && rollouts.data.length === 0 && <p className="text-sm">Belum ada penerapan standar untuk site ini.</p>}
    {rollouts.data?.map((row) => <details key={row.id} className="rounded border p-3">
      <summary className="cursor-pointer text-sm font-medium">{row.template_name} · Versi {row.version} · {labels[row.status] ?? row.status} · Efektif {row.effective_date}</summary>
      <Plan rows={row.rows} />
    </details>)}
    {canPublish && office && <>
      <label className="grid gap-1 text-sm">Template standar<Select value={template} disabled={busy} onChange={(event) => {
        setTemplate(event.target.value); setVersion(""); setRequired({}); setPreview(undefined); publish.reset(); schedule.reset();
      }}><option value="">Pilih template</option>{catalog.data?.map((row) => <option key={row.id} value={row.id}>{row.name}</option>)}</Select></label>
      {latest && <details className="rounded border p-3">
        <summary className="cursor-pointer font-medium">Terbitkan versi dari konfigurasi site terpilih</summary>
        <p className="my-2 text-sm text-muted-foreground">Centang item wajib kontrak. Lokasi yang sudah dipilih di atas menjadi sumber versi baru.</p>
        <div className="my-2 max-h-64 space-y-2 overflow-auto">{candidates.map(({ area, item, key, inherited }) =>
          <label key={key} className="flex items-center gap-2 text-sm">
            <input type="checkbox" disabled={busy} checked={required[key] ?? inherited}
              onChange={(event) => setRequired({ ...required, [key]: event.target.checked })} />
            {area.name} · {item.label}
          </label>)}</div>
        <Button variant="outline" disabled={busy || !areas.data?.length} onClick={() => publish.mutate()}>Terbitkan versi {latest.version + 1}</Button>
      </details>}
      {template && <div className="space-y-3 rounded border p-3">
        <h3 className="font-medium">Jadwalkan penerapan</h3>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="grid gap-1 text-sm">Versi<Select value={version} disabled={busy} onChange={(event) => {
            setVersion(event.target.value); setPreview(undefined);
          }}><option value="">Pilih versi</option>{versions.data?.versions.map((row) =>
            <option key={row.version} value={row.version}>Versi {row.version}{row.version === latest?.version ? " · terbaru" : ""}</option>
          )}</Select></label>
          <label className="grid gap-1 text-sm">Tanggal efektif (waktu lokal site)<Input type="date" value={date} disabled={busy}
            onChange={(event) => { setDate(event.target.value); setPreview(undefined); }} /></label>
        </div>
        <OfficePicker ariaLabel="Tambahkan site tujuan standar" placeholder="Tambahkan site tujuan" value="" disabled={busy || targets.length >= 30}
          onChange={(id) => { if (id) addSite.mutate(id); }} />
        <div className="flex flex-wrap gap-2">{targets.map((site) =>
          <Button key={site.id} size="sm" variant="outline" disabled={busy} onClick={() => {
            setTargets(targets.filter((row) => row.id !== site.id)); setPreview(undefined);
          }} aria-label={`Hapus ${site.name}`}>{site.name} ×</Button>)}</div>
        {preview && <div className="space-y-2">
          <p role="status">{preview.scheduled ? "Penerapan telah dikonfirmasi." : "Tinjau perubahan sebelum mengonfirmasi penerapan."}</p>
          {preview.sites.map((site) => <details key={site.office_id} className="rounded border p-2">
            <summary className="cursor-pointer text-sm">{site.office_name} · {site.rows.filter((row) => row.status === "review").length} perlu tinjauan</summary>
            <Plan rows={site.rows} />
          </details>)}
        </div>}
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" disabled={busy || !version || !date || !targets.length} onClick={() => schedule.mutate(undefined)}>Pratinjau dampak</Button>
          {preview && !preview.scheduled && <Button disabled={busy} onClick={() => schedule.mutate(preview.preview_token)}>Konfirmasi penerapan</Button>}
        </div>
      </div>}
    </>}
  </Card>;
}
