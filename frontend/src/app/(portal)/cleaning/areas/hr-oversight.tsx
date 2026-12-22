"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { OfficePicker } from "@/components/shared/entity-pickers";
import { Alert } from "@/components/ui/feedback";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";

interface Issue {
  kind: keyof typeof labels;
  area_id: string | null;
  area_name: string;
  shift_id: string | null;
  shift_name?: string | null;
  duty_date: string;
  employee_name?: string;
  count?: number;
  reason?: string;
}

interface Location {
  office_id: string;
  office_name: string;
  client_names: string[];
  schedule_published: boolean;
  require_hr_for_priority: boolean;
  issues: Issue[];
}

export interface BoardFocus {
  office: string;
  day: string;
  shift: string;
  area: string;
}

const labels = {
  unassigned: "Area tanpa petugas",
  understaffed: "Petugas kurang",
  conflict: "Bentrok penugasan",
  inspection_pending: "Menunggu inspeksi",
  standard_outdated: "Versi standar tertinggal atau perlu ditinjau",
  standard_missing: "Standar belum diterapkan",
  overdue: "Pekerjaan terlambat",
  repeated: "Temuan berulang",
  awaiting_hr: "Menunggu persetujuan HR",
};

export function HrOversight({ openBoard, openStandards }: { openBoard: (focus: BoardFocus) => void; openStandards: (office: string) => void }) {
  const [client, setClient] = useState("");
  const [office, setOffice] = useState("");
  const [page, setPage] = useState(1);
  const [day, setDay] = useState(() => new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Jakarta", dateStyle: "short" }).format(new Date()));
  const cache = useQueryClient();
  const summary = useQuery({
    queryKey: ["cleaning", "oversight", day, client.trim(), office, page],
    enabled: Boolean(day),
    queryFn: () => api.get<{ items: Location[]; total: number; pages: number }>(`${endpoints.cleaning.oversight}/portfolio`, { params: { duty_date: day, client: client.trim() || undefined, office_id: office || undefined, page } }),
  });
  const policy = useMutation({
    mutationFn: (site: Location) => api.put(`${endpoints.cleaning.oversight}/${site.office_id}/policy`, {
      require_hr_for_priority: !site.require_hr_for_priority,
    }),
    onSuccess: () => cache.invalidateQueries({ queryKey: ["cleaning"] }),
  });
  return (
    <div className="space-y-3">
      <div className="grid gap-2 md:grid-cols-3">
      <label className="grid gap-1 text-sm font-medium">Tanggal ringkasan
        <Input type="date" value={day} onChange={(event) => { setDay(event.target.value); setPage(1); }} />
      </label>
      <label className="grid gap-1 text-sm font-medium">Klien
        <Input value={client} placeholder="Cari nama klien" onChange={(event) => { setClient(event.target.value); setPage(1); }} />
      </label>
      <div className="grid gap-1 text-sm font-medium"><span>Site</span><OfficePicker ariaLabel="Filter site ringkasan HR"
        value={office} placeholder="Semua site" onChange={(id) => { setOffice(id); setPage(1); }} />
        {office && <Button variant="ghost" size="sm" onClick={() => { setOffice(""); setPage(1); }}>Semua site</Button>}
      </div></div>
      <p className="text-sm text-muted-foreground">Temuan berulang dihitung dari laporan kendala dan permintaan perbaikan selama tujuh hari sampai tanggal yang dipilih.</p>
      {summary.isError && <Alert variant="destructive">{summary.error.message}</Alert>}
      {policy.isError && <Alert variant="destructive">{policy.error.message}</Alert>}
      {day && summary.isPending && <p className="text-sm">Memuat ringkasan lokasi…</p>}
      {summary.isSuccess && !summary.data.items.length && <p className="text-sm">Tidak ada site yang cocok dengan filter.</p>}
      {summary.data?.items.map((site) => <Card key={site.office_id} className="gap-3 p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="font-semibold">{site.office_name} · {site.issues.length} pengecualian</h3>
          {site.client_names.length > 0 && <p className="text-sm text-muted-foreground">{site.client_names.join(", ")}</p>}
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={site.require_hr_for_priority} disabled={policy.isPending}
              onChange={() => policy.mutate(site)} />
            Persetujuan HR untuk hasil inspeksi area prioritas
          </label>
        </div>
        {!site.schedule_published && <p className="text-sm text-muted-foreground">Jadwal untuk tanggal ini belum terbit.</p>}
        {!site.issues.length && <p className="text-sm text-muted-foreground">Tidak ada pengecualian yang tercatat.</p>}
        {site.issues.map((issue, index) => <div key={`${issue.kind}-${issue.area_id}-${index}`}
          className="flex flex-wrap items-center justify-between gap-2 border-t pt-2 text-sm">
          <div>
            <p className="font-medium">{labels[issue.kind]} · {issue.area_name}</p>
            <p className="text-muted-foreground">{issue.duty_date}
              {issue.shift_name && ` · ${issue.shift_name}`}{issue.employee_name && ` · ${issue.employee_name}`}
              {issue.count && ` · ${issue.count} temuan`}{issue.reason && ` · ${issue.reason}`}
            </p>
          </div>
          <Button variant="outline" size="sm" onClick={() => issue.kind.startsWith("standard_") ? openStandards(site.office_id) : openBoard({
            office: site.office_id, day: issue.duty_date, shift: issue.shift_id ?? "", area: issue.area_id ?? "",
          })}>{issue.kind.startsWith("standard_") ? "Buka standar" : "Buka area"}</Button>
        </div>)}
      </Card>)}
      {!!summary.data?.total && <div className="flex flex-wrap items-center gap-2 text-sm">
        <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => setPage(page - 1)}>Sebelumnya</Button>
        Halaman {page} dari {summary.data.pages} · {summary.data.total} site
        <Button variant="outline" size="sm" disabled={page >= summary.data.pages} onClick={() => setPage(page + 1)}>Berikutnya</Button>
      </div>}
    </div>
  );
}
