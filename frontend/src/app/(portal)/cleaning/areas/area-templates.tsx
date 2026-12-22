"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { OfficePicker } from "@/components/shared/entity-pickers";
import { Alert } from "@/components/ui/feedback";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { api } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";

type Template = { id: string; name: string; category: string | null; area_count: number };
type Preview = { preview_token: string; added: number; applied: boolean; sites: {
  office_id: string; name: string; rows: {
    code: string; name: string; parent_code: string | null; status: "add" | "skip" | "review"; reason: string | null;
  }[];
}[] };
const labels = { add: "Tambah", skip: "Sudah ada", review: "Perlu ditinjau" };

export function AreaTemplates({ initialOffice }: { initialOffice: string }) {
  const cache = useQueryClient();
  const [office, setOffice] = useState(initialOffice);
  const [mode, setMode] = useState<"site" | "template">("site");
  const [template, setTemplate] = useState("");
  const [name, setName] = useState("");
  const [category, setCategory] = useState("");
  const [targets, setTargets] = useState<{ id: string; name: string }[]>([]);
  const [preview, setPreview] = useState<Preview>();
  const catalog = useQuery({
    queryKey: ["cleaning", "templates", office],
    queryFn: () => api.get<Template[]>(endpoints.cleaning.templates, { params: { office_id: office } }),
    enabled: Boolean(office),
  });
  const save = useMutation({
    mutationFn: () => api.post<Template>(endpoints.cleaning.templates, {
      source_office_id: office, name: name.trim(), category: category.trim() || null,
    }),
    onSuccess: async (result) => {
      setTemplate(result.id); setMode("template"); setPreview(undefined); setName(""); setCategory("");
      await cache.invalidateQueries({ queryKey: ["cleaning", "templates"] });
    },
  });
  const addTarget = useMutation({
    mutationFn: (id: string) => api.get<{ id: string; name: string }>(endpoints.offices.detail(id)),
    onSuccess: (site) => {
      setTargets((old) => old.some((row) => row.id === site.id) ? old : [...old, site]);
      setPreview(undefined);
    },
  });
  const apply = useMutation({
    mutationFn: (token?: string) => api.post<Preview>(endpoints.cleaning.applyTemplate, {
      template_id: mode === "template" ? template : undefined,
      source_office_id: mode === "site" ? office : undefined,
      target_office_ids: targets.map((site) => site.id), preview_token: token,
    }),
    onSuccess: async (result) => {
      setPreview(result);
      if (result.applied) await cache.invalidateQueries({ queryKey: ["cleaning"] });
    },
  });
  const busy = apply.isPending || save.isPending || addTarget.isPending;
  const selectable = Boolean(office && targets.length && (mode === "site" || template));
  const error = catalog.error || save.error || addTarget.error || apply.error;
  return <Card><CardHeader><CardTitle>Template area & checklist</CardTitle>
    <p className="text-sm text-muted-foreground">Simpan susunan lantai dan paket sebagai template, atau salin dari satu site ke beberapa site.</p>
  </CardHeader><CardContent className="space-y-4">
    <OfficePicker ariaLabel="Site sumber template" placeholder="Pilih site sumber atau organisasi" value={office} disabled={busy}
      onChange={(value) => { setOffice(value); setTemplate(""); setTargets([]); setPreview(undefined); apply.reset(); }} />
    {office && <div className="flex flex-wrap items-end gap-2 rounded border p-3">
      <label className="grid gap-1 text-sm">Nama template<Input value={name} maxLength={150} onChange={(event) => setName(event.target.value)} disabled={busy} /></label>
      <label className="grid gap-1 text-sm">Kategori (opsional)<Input value={category} maxLength={80} placeholder="Tipe gedung atau kontrak" onChange={(event) => setCategory(event.target.value)} disabled={busy} /></label>
      <Button variant="outline" disabled={busy || !name.trim()} onClick={() => save.mutate()}>Simpan dari site ini</Button>
    </div>}
    {office && <div className="grid gap-3 sm:grid-cols-2">
      <label className="grid gap-1 text-sm">Sumber penyalinan<Select value={mode} disabled={busy} onChange={(event) => {
        const next = event.target.value as typeof mode;
        setMode(next); setPreview(undefined); apply.reset();
        if (next === "site") setTargets((old) => old.filter((item) => item.id !== office));
      }}><option value="site">Salin dari site lain</option><option value="template">Pakai template tersimpan</option></Select></label>
      {mode === "template" && <label className="grid gap-1 text-sm">Template
        <Select value={template} disabled={busy || catalog.isPending} onChange={(event) => { setTemplate(event.target.value); setPreview(undefined); apply.reset(); }}>
          <option value="">Pilih template</option>{catalog.data?.map((item) => <option key={item.id} value={item.id}>{item.name} · {item.category || "Umum"} · {item.area_count} area</option>)}
        </Select>
      </label>}
      <div className="grid gap-1 text-sm"><span>Site tujuan ({targets.length}/30)</span>
        <OfficePicker ariaLabel="Tambah site tujuan template" placeholder="Cari dan tambahkan site tujuan" value="" disabled={busy || targets.length >= 30}
          onChange={(id) => { apply.reset(); if (id && !targets.some((site) => site.id === id) && (mode !== "site" || id !== office)) addTarget.mutate(id); }} />
        {mode === "site" && <span className="text-xs text-muted-foreground">Pilih site lain dalam organisasi yang sama.</span>}
      </div>
    </div>}
    <div className="flex flex-wrap gap-2">{targets.map((site) =>
      <Button key={site.id} variant="outline" size="sm" disabled={busy} aria-label={`Hapus ${site.name}`}
        onClick={() => { setTargets(targets.filter((row) => row.id !== site.id)); setPreview(undefined); apply.reset(); }}>{site.name} ×</Button>)}</div>
    {error && <Alert variant="destructive">{error.message}</Alert>}
    {preview && <section className="space-y-2 text-sm">
      <p role="status">{preview.added} area {preview.applied ? "ditambahkan" : "siap ditambahkan"} · Konfigurasi site yang sudah ada dipertahankan</p>
      {preview.sites.map((site) => {
        const counts = site.rows.reduce((acc, row) => ({ ...acc, [row.status]: acc[row.status] + 1 }), { add: 0, skip: 0, review: 0 });
        return <details key={site.office_id} className="rounded border p-2">
          <summary className="cursor-pointer">{site.name} · {counts.add} tambah · {counts.skip} lewati · {counts.review} tinjau</summary>
          <ul className="mt-2 max-h-64 space-y-1 overflow-auto">{site.rows.map((row) => <li key={row.code}>
            {row.code} · {row.name}{row.parent_code && ` · ${row.parent_code}`} · {labels[row.status]}{row.reason && ` · ${row.reason}`}
          </li>)}</ul>
        </details>;
      })}
    </section>}
    <div className="flex gap-2">
      <Button variant="outline" disabled={busy || !selectable} onClick={() => apply.mutate(undefined)}>Tinjau pratinjau</Button>
      <Button disabled={busy || !preview?.added || preview.applied} onClick={() => apply.mutate(preview?.preview_token)}>Terapkan ke site tujuan</Button>
    </div>
  </CardContent></Card>;
}
