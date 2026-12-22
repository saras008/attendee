"use client";

import { Plus, QrCode, Route as RouteIcon, Search } from "lucide-react";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Pagination } from "@/components/shared/pagination";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Select } from "@/components/ui/select";
import { api } from "@/lib/api/client";
import { cn, formatDateTime, formatNumber } from "@/lib/utils";
import { endpoints } from "@/lib/api/endpoints";
import type { GuardCheckpoint, Paginated } from "@/lib/api/types";
import { CheckpointLabel } from "./checkpoint-label";

type Route = { id: string; name: string; status: string };
type Checkpoint = GuardCheckpoint & { office_name: string; routes: Route[]; can_approve?: boolean; has_reference_photo?: boolean };
type Impact = { routes: Route[]; assignments: { id: string; duty_date: string; route_name: string }[] };

type HistoryItem = {
  id: string; action: string; actor: string | null; created_at: string;
  before: Record<string, unknown> | null;
  after: { reason?: string; decision?: string; changes?: Record<string, unknown>; qr_replaced?: boolean } | null;
};
const historyLabels: Record<string, string> = {
  "guard.checkpoint_drafted": "Draf lapangan dikirim",
  "guard.checkpoint_draft_approved": "Draf disetujui",
  "guard.checkpoint_created": "Checkpoint dibuat",
  "guard.checkpoint_updated": "Checkpoint diperbarui",
  "guard.patrol_scan_reviewed": "Keputusan tinjauan scan",
};
const changeLabels: Record<string, string> = {
  verification_method: "Metode verifikasi", latitude: "Latitude", longitude: "Longitude",
  indoor_reference: "Penanda fisik", requires_scan_photo: "Wajib foto", status: "Status",
  geofence_radius_meters: "Radius", name: "Nama", code: "Kode",
};
function historyValue(value: unknown) {
  if (value === true || value === false) return value ? "Ya" : "Tidak";
  if (value === "qr_primary") return "QR utama";
  if (value === "qr_gps") return "QR + GPS";
  return value == null ? "—" : String(value);
}

export function CheckpointCatalog({ officeId, onAdd, onEdit }: {
  officeId: string; onAdd: () => void; onEdit: (point: GuardCheckpoint) => void;
}) {
  const client = useQueryClient();
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [change, setChange] = useState<Checkpoint | null>(null);
  const [label, setLabel] = useState<Checkpoint | null>(null);
  const [token, setToken] = useState("");
  const [verifiedToken, setVerifiedToken] = useState("");
  const [draft, setDraft] = useState<Checkpoint | null>(null);
  const [approvalReason, setApprovalReason] = useState("");
  const [historyPoint, setHistoryPoint] = useState<Checkpoint | null>(null);
  const [historyPage, setHistoryPage] = useState(1);
  const history = useQuery({
    queryKey: ["guard", "checkpoint-history", historyPoint?.id, historyPage],
    queryFn: () => api.get<Paginated<HistoryItem>>(`${endpoints.guard.checkpoint(historyPoint!.id)}/history`, {
      params: { page: historyPage, page_size: 10 },
    }),
    enabled: Boolean(historyPoint),
  });
  const approve = useMutation({
    gcTime: 0,
    mutationFn: () => api.post<{ name: string; code: string; qr_token: string }>(
      `${endpoints.guard.checkpoint(draft!.id)}/approve-draft`, { reason: approvalReason.trim() },
    ),
    onSuccess: () => client.invalidateQueries({ queryKey: ["guard"] }),
  });
  const filterParams = { office_id: officeId || undefined, search: search.trim() || undefined };
  const catalog = useQuery({
    queryKey: ["guard", "checkpoint-catalog", officeId, search.trim(), status, page],
    queryFn: () => api.get<Paginated<Checkpoint>>(endpoints.guard.checkpointCatalog, {
      params: { ...filterParams, status: status || undefined, page, page_size: 20 },
    }),
  });
  const activeCount = useQuery({
    queryKey: ["guard", "checkpoint-catalog", "active-total", officeId, search.trim()],
    queryFn: async () => (await api.get<Paginated<Checkpoint>>(endpoints.guard.checkpointCatalog, {
      params: { ...filterParams, status: "active", page: 1, page_size: 1 },
    })).total,
    enabled: status === "",
  });
  const activeTotal = status === "active" ? catalog.data?.total : status === "" ? activeCount.data : undefined;
  const impact = useQuery({
    queryKey: ["guard", "checkpoint-impact", change?.id],
    queryFn: () => api.get<Impact>(endpoints.guard.checkpointImpact(change!.id)),
    enabled: Boolean(change),
    staleTime: 0,
  });
  const update = useMutation({
    mutationFn: (point: Checkpoint) => api.patch(endpoints.guard.checkpoint(point.id), { status: point.status === "active" ? "inactive" : "active" }),
    onSuccess: async () => {
      setChange(null);
      await client.invalidateQueries({ queryKey: ["guard"] });
    },
  });
  const verify = useMutation({
    mutationFn: ({ id, currentToken }: { id: string; currentToken: string }) => api.post(endpoints.guard.verifyCheckpointLabel(id), { token: currentToken }),
    onSuccess: (_, { currentToken }) => setVerifiedToken(currentToken),
  });

  return <>
    <Card className="border-slate-200 bg-white"><CardContent className="space-y-5 p-5">
      <div className="flex flex-wrap items-center gap-2.5">
        <div className="relative w-full sm:w-64">
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-slate-500" aria-hidden="true" />
          <Input className="bg-slate-50 pl-9" aria-label="Cari checkpoint" placeholder="Cari nama atau kode" value={search}
            onChange={(event) => { setSearch(event.target.value); setPage(1); }} />
        </div>
        <Select className="w-auto bg-slate-50 sm:min-w-40" aria-label="Status checkpoint" value={status} onChange={(event) => { setStatus(event.target.value); setPage(1); }}>
          <option value="">Semua status</option><option value="active">Aktif</option><option value="inactive">Nonaktif</option><option value="draft">Draf lapangan</option>
        </Select>
        {activeTotal != null && <Badge variant="success" className="gap-1.5">
          <QrCode className="size-3.5" aria-hidden="true" />{formatNumber(activeTotal)} checkpoint aktif
        </Badge>}
        <Button className="bg-blue-700 hover:bg-blue-800 sm:ml-auto" onClick={onAdd}>
          <Plus aria-hidden="true" /> Tambah Checkpoint
        </Button>
      </div>
      {catalog.isPending && <p className="text-sm text-muted-foreground">Memuat checkpoint…</p>}
      {catalog.isError && <p role="alert" className="text-sm text-destructive">{catalog.error.message}</p>}
      {catalog.data?.items.length ? <>
        <div className="overflow-x-auto rounded-lg border border-slate-200">
          <table className="w-full min-w-[48rem] text-left text-sm">
            <caption className="sr-only">Daftar checkpoint patroli</caption>
            <thead className="border-b border-slate-200 bg-slate-100 text-xs uppercase tracking-wide text-slate-600 [&_th]:px-3 [&_th]:py-3">
              <tr><th scope="col">Checkpoint</th><th scope="col">Lokasi</th><th scope="col">Status</th><th scope="col">Rute yang memakai checkpoint</th><th scope="col" className="text-right">Aksi</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {catalog.data.items.map((point) => {
                const tone = point.office_id.split("").reduce((sum, char) => sum + char.charCodeAt(0), 0) % 2
                  ? "bg-teal-100 text-teal-900" : "bg-indigo-100 text-indigo-900";
                return <tr key={point.id} className="hover:bg-slate-50 [&>td]:px-3 [&>td]:py-3">
                  <td>
                    <div className="flex items-center gap-2.5">
                      <span className={cn("rounded-lg p-2", tone)}><QrCode className="size-4" aria-hidden="true" /></span>
                      <div><p className="font-semibold">{point.name}</p><p className="font-mono text-xs text-muted-foreground">{point.code}</p>{point.verification_method === "qr_primary" && <p className="text-xs text-indigo-800">QR utama · {point.indoor_reference}</p>}</div>
                    </div>
                  </td>
                  <td><Badge className={tone}>{point.office_name}</Badge></td>
                  <td><Badge variant={point.field_draft ? "warning" : point.status === "active" ? "success" : "secondary"}>{point.field_draft ? "Menunggu tinjauan" : point.status === "active" ? "Aktif" : "Nonaktif"}</Badge></td>
                  <td>{point.routes.length ? <ul className="flex flex-wrap gap-1.5">
                    {point.routes.map((route) => <li key={route.id}><Badge variant="outline" className="gap-1 rounded-md bg-slate-50">
                      <RouteIcon className="size-3 text-blue-700" aria-hidden="true" />{route.name}
                    </Badge></li>)}
                  </ul> : <span className="text-muted-foreground">—</span>}</td>
                  <td><div className="flex flex-wrap justify-end gap-1">
                    <Button size="sm" variant="ghost" onClick={() => onEdit(point)}>Edit</Button>
                    <Button size="sm" variant="ghost" onClick={() => { setHistoryPage(1); setHistoryPoint(point); }}>Riwayat</Button>
                    {point.field_draft ? (
                      <Button size="sm" variant="outline" onClick={() => { approve.reset(); setApprovalReason(""); setDraft(point); }}>
                        Tinjau draf
                      </Button>
                    ) : <>
                      <Button size="sm" variant="ghost" className="bg-indigo-100 text-indigo-900 hover:bg-indigo-200" onClick={() => {
                        setLabel(point); setToken(""); setVerifiedToken(""); verify.reset();
                      }}><QrCode aria-hidden="true" /> Cetak QR</Button>
                      <Button size="sm" variant="outline" onClick={() => { update.reset(); setChange(point); }}>
                        {point.status === "active" ? "Nonaktifkan" : "Aktifkan"}
                      </Button>
                    </>}
                  </div></td>
                </tr>;
              })}
            </tbody>
          </table>
        </div>
        <Pagination result={catalog.data} page={page} onPageChange={setPage} />
      </> : catalog.data && <p className="rounded-md bg-slate-50 p-3 text-sm text-muted-foreground">Tidak ada checkpoint pada filter ini.</p>}
    </CardContent></Card>
    <Dialog open={Boolean(draft)} onOpenChange={(open) => {
      if (!open && !approve.isPending) { setDraft(null); approve.reset(); }
    }}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{approve.data ? "Checkpoint aktif · cetak label" : "Tinjau draf checkpoint"}</DialogTitle>
          <DialogDescription>{draft?.name} · {draft?.office_name}</DialogDescription>
        </DialogHeader>
        {approve.data ? <CheckpointLabel token={approve.data.qr_token} name={approve.data.name} code={approve.data.code} printable /> : <>
          <p className="text-sm">{draft?.indoor_reference || (draft?.latitude != null ? `${draft.latitude}, ${draft.longitude}` : "—")}</p>
          {draft?.has_reference_photo && <a className="text-sm font-medium text-blue-700 underline" target="_blank" rel="noreferrer"
            href={`/api/backend/${endpoints.guard.checkpoint(draft.id)}/reference-photo`}>Buka foto referensi</a>}
          {draft?.can_approve ? <>
            <label className="grid gap-1 text-sm">Alasan persetujuan
              <Textarea value={approvalReason} maxLength={500} onChange={(event) => setApprovalReason(event.target.value)} />
            </label>
            <DialogFooter><Button disabled={approve.isPending || approvalReason.trim().length < 3}
              onClick={() => approve.mutate()}>Setujui dan aktifkan</Button></DialogFooter>
          </> : <p className="text-sm text-muted-foreground">Persetujuan dilakukan oleh pengelola lain dalam cakupan lokasi.</p>}
          {approve.isError && <p role="alert" className="text-sm text-destructive">{approve.error.message}</p>}
        </>}
      </DialogContent>
    </Dialog>
    <Dialog open={Boolean(historyPoint)} onOpenChange={(open) => { if (!open) setHistoryPoint(null); }}>
      <DialogContent>
        <DialogHeader><DialogTitle>Riwayat checkpoint</DialogTitle>
          <DialogDescription>{historyPoint?.name} · {historyPoint?.office_name}</DialogDescription>
        </DialogHeader>
        {historyPoint?.has_reference_photo && <a className="text-sm text-blue-700 underline" target="_blank" rel="noreferrer"
          href={`/api/backend/${endpoints.guard.checkpoint(historyPoint.id)}/reference-photo`}>Buka foto referensi</a>}
        {history.isPending ? <p className="text-sm">Memuat riwayat…</p> : history.isError ? <p role="alert">{history.error.message}</p>
          : history.data.items.length ? <ul className="max-h-72 divide-y overflow-y-auto text-sm">
            {history.data.items.map((item) => <li key={item.id} className="space-y-1 py-2">
              <p className="font-medium">{historyLabels[item.action] ?? item.action}</p>
              <p className="text-xs text-muted-foreground">{item.actor ?? "Pengguna tidak tersedia"} · {formatDateTime(item.created_at)}</p>
              {item.after?.reason && <p>{item.after.reason}</p>}
              {item.after?.decision && <p>{item.after.decision === "approved" ? "Scan disetujui" : "Scan ditolak"}</p>}
              {item.after?.qr_replaced && <p>Token QR diganti.</p>}
              {Object.entries(item.after?.changes ?? {}).map(([field, value]) => <p key={field} className="text-xs">
                {changeLabels[field] ?? field} · {historyValue(item.before?.[field])} → {historyValue(value)}
              </p>)}
            </li>)}
          </ul> : <p className="text-sm text-muted-foreground">Belum ada riwayat.</p>}
        <Pagination result={history.data} page={historyPage} onPageChange={setHistoryPage} />
      </DialogContent>
    </Dialog>
    <Dialog open={Boolean(change)} onOpenChange={(open) => { if (!open && !update.isPending) setChange(null); }}>
      <DialogContent>
        <DialogHeader><DialogTitle>{change?.status === "active" ? "Nonaktifkan" : "Aktifkan"} checkpoint</DialogTitle>
          <DialogDescription>{change?.name} · {change?.code}</DialogDescription></DialogHeader>
        {impact.isFetching && <p className="text-sm">Memeriksa rute dan putaran yang memakai checkpoint…</p>}
        {impact.isError && <p role="alert" className="text-destructive">{impact.error.message}</p>}
        {impact.data && <div className="space-y-2 text-sm">
          <p><strong>Rute terkait</strong> {impact.data.routes.map((route) => route.name).join(", ") || "Tidak ada"}</p>
          {change?.status === "active" && impact.data.routes.length > 0 && <p>Rute terkait perlu ditinjau sebelum ditugaskan kembali.</p>}
          {impact.data.assignments.length > 0 && <>
            <p>Checkpoint masih dipakai oleh putaran berikut.</p>
            <ul className="max-h-40 list-inside list-disc overflow-auto">
              {impact.data.assignments.map((item) => <li key={item.id}>{item.route_name} · {item.duty_date}</li>)}
            </ul>
          </>}
        </div>}
        {update.isError && <p role="alert" className="text-sm text-destructive">{update.error.message}</p>}
        <DialogFooter><Button variant="outline" onClick={() => setChange(null)}>Batal</Button>
          <Button disabled={update.isPending || impact.isFetching || !impact.data || Boolean(impact.data?.assignments.length)}
            onClick={() => { if (change) update.mutate(change); }}>Konfirmasi</Button></DialogFooter>
      </DialogContent>
    </Dialog>
    <Dialog open={Boolean(label)} onOpenChange={(open) => { if (!open) { setLabel(null); setToken(""); setVerifiedToken(""); verify.reset(); } }}>
      <DialogContent>
        <DialogHeader><DialogTitle>Cetak QR checkpoint</DialogTitle><DialogDescription>{label?.name} · {label?.code}</DialogDescription></DialogHeader>
        <form className="space-y-3" onSubmit={(event) => {
          event.preventDefault();
          if (label) verify.mutate({ id: label.id, currentToken: token });
        }}>
          <label className="grid gap-1 text-sm">Token QR yang sudah terdaftar
            <Input type="password" autoComplete="off" value={token} onChange={(event) => { setToken(event.target.value); setVerifiedToken(""); }} />
          </label>
          <Button type="submit" disabled={token.length < 8 || verify.isPending}>Verifikasi dan pratinjau</Button>
          {verify.isError && <p role="alert" className="text-sm text-destructive">{verify.error.message}</p>}
        </form>
        {verifiedToken && token === verifiedToken && label && <CheckpointLabel token={verifiedToken} name={label.name} code={label.code} printable />}
      </DialogContent>
    </Dialog>
  </>;
}
