"use client";

import { Bell, CalendarClock, ShieldAlert, ShieldCheck, Users } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/feedback";
import { TermHelp } from "@/components/shared/term-help";
import { Table, TableHeader, TableHead, TableBody, TableRow, TableCell } from "@/components/ui/table";
import type { DashboardCommandCenter } from "@/lib/api/types";
import { cn, formatDate, formatNumber, titleize } from "@/lib/utils";

const toneClass: Record<string, string> = {
  default: "text-foreground",
  success: "text-emerald-700",
  warning: "text-amber-700",
  danger: "text-red-700",
  info: "text-blue-700",
};

const rosterStatusLabels: Record<string, string> = {
  assigned: "Terjadwal",
  checked_in: "Sudah check-in",
  checked_out: "Sudah check-out",
  completed: "Selesai",
  missed: "Terlewat",
  replaced: "Digantikan",
  cancelled: "Dibatalkan",
};

const findingLabels: Record<string, string> = {
  normal: "Normal",
  anomaly: "Anomali",
  incident: "Insiden",
};

function Metric({ label, value, tone, detail }: { label: string; value: number; tone: string; detail?: string | null }) {
  return (
    <div className="rounded-md border bg-card p-4">
      <p className="text-xs font-medium text-muted-foreground">{label}</p>
      <p className={cn("mt-1 text-2xl font-semibold", toneClass[tone] ?? toneClass.default)}>{formatNumber(value)}</p>
      {detail ? <p className="mt-1 text-xs text-muted-foreground">{detail}</p> : null}
    </div>
  );
}

export function CommandCenter({ data }: { data: DashboardCommandCenter }) {
  return (
    <section aria-labelledby="command-center" className="space-y-3">
      <div className="flex items-center gap-2">
        <ShieldCheck className="size-4 text-muted-foreground" />
        <h2 id="command-center" className="text-sm font-semibold uppercase tracking-wide text-muted-foreground">Pusat kendali operasional</h2>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-6">
        {data.metrics.map((m) => <Metric key={m.key} label={m.label} value={m.value} tone={m.tone} detail={m.detail} />)}
      </div>

      <div className="grid gap-4 xl:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2"><CalendarClock className="size-4" /> <TermHelp term="roster" /> hari ini</CardTitle>
            <CardDescription>Penugasan pos, status, dan <TermHelp term="BKO" /> pada cakupan lokasi Anda.</CardDescription>
          </CardHeader>
          <CardContent>
            {data.roster_today.length ? (
              <>
                <div className="mobile-operations space-y-2">
                  {data.roster_today.map((r) => (
                    <div key={r.id} className="rounded-md border p-3">
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <p className="font-medium">{r.post_name}</p>
                          <p className="text-xs text-muted-foreground">{r.employee_name ?? "Belum ditugaskan"} · {r.employee_number ?? "—"}</p>
                        </div>
                        <Badge variant={r.status === "checked_in" ? "success" : r.status === "assigned" ? "secondary" : "outline"}>{rosterStatusLabels[r.status] ?? titleize(r.status)}</Badge>
                      </div>
                      <p className="mt-2 text-xs text-muted-foreground">{formatDate(r.planned_start)} - {formatDate(r.planned_end)}</p>
                      {r.is_bko ? <Badge variant="warning" className="mt-2"><TermHelp term="BKO" /></Badge> : null}
                    </div>
                  ))}
                </div>
                <div className="desktop-operations">
                  <Table>
                    <TableHeader><TableRow><TableHead>Pos</TableHead><TableHead>Personel</TableHead><TableHead>Jadwal</TableHead><TableHead>Status</TableHead></TableRow></TableHeader>
                    <TableBody>
                      {data.roster_today.map((r) => (
                        <TableRow key={r.id}>
                          <TableCell><div className="font-medium">{r.post_name}</div>{r.is_bko ? <Badge variant="warning" className="mt-1"><TermHelp term="BKO" /></Badge> : null}</TableCell>
                          <TableCell><div>{r.employee_name ?? "—"}</div><div className="text-xs text-muted-foreground">{r.employee_number ?? ""}</div></TableCell>
                          <TableCell className="text-xs text-muted-foreground">{formatDate(r.planned_start)} - {formatDate(r.planned_end)}</TableCell>
                          <TableCell><Badge variant={r.status === "checked_in" ? "success" : r.status === "assigned" ? "secondary" : "outline"}>{rosterStatusLabels[r.status] ?? titleize(r.status)}</Badge></TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </div>
              </>
            ) : (
              <EmptyState
                kind="no_data"
                title="Belum ada penugasan"
                description="Buat penugasan untuk tanggal dan lokasi ini agar status personel dapat dipantau."
              />
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2"><Bell className="size-4" /> Notifikasi operasional</CardTitle>
            <CardDescription>SOS dan notifikasi operasional dalam cakupan Anda.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {data.notifications.length ? data.notifications.map((n) => (
              <div key={n.id} className="rounded-md border p-3">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <p className="font-medium">{n.title}</p>
                    <p className="text-xs text-muted-foreground">{formatDate(n.created_at)} · {titleize(n.notification_type)} · {titleize(n.priority)}</p>
                  </div>
                  <Badge variant={n.acknowledged_at ? "secondary" : "danger"}>{n.acknowledged_at ? "Ditinjau" : "Terbuka"}</Badge>
                </div>
                <p className="mt-1 text-sm text-muted-foreground">{n.body}</p>
              </div>
            )) : <EmptyState kind="no_data" title="Tidak ada notifikasi" description="Tidak ada notifikasi baru dalam cakupan saat ini." />}
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-4 xl:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2"><Users className="size-4" /> Patroli dan temuan</CardTitle>
            <CardDescription>Pemindaian patroli, temuan, dan insiden terbaru.</CardDescription>
          </CardHeader>
          <CardContent>
            {data.recent_patrols.length ? (
              <>
                <div className="mobile-operations space-y-2">
                  {data.recent_patrols.map((p) => (
                    <div key={p.id} className="rounded-md border p-3">
                      <div className="flex items-start justify-between gap-2">
                        <div><p className="font-medium">{p.checkpoint_name ?? "Titik patroli"}</p><p className="text-xs text-muted-foreground">{p.employee_name ?? "—"} · {formatDate(p.scanned_at)}</p></div>
                        <Badge variant={p.finding_status === "normal" ? "success" : p.finding_status === "anomaly" ? "warning" : "danger"}>{findingLabels[p.finding_status] ?? titleize(p.finding_status)}</Badge>
                      </div>
                      {p.note ? <p className="mt-2 text-xs text-muted-foreground">{p.note}</p> : null}
                    </div>
                  ))}
                </div>
                <div className="desktop-operations">
                  <Table>
                    <TableHeader><TableRow><TableHead>Waktu</TableHead><TableHead>Titik patroli</TableHead><TableHead>Petugas</TableHead><TableHead>Temuan</TableHead></TableRow></TableHeader>
                    <TableBody>
                      {data.recent_patrols.map((p) => (
                        <TableRow key={p.id}>
                          <TableCell className="text-xs text-muted-foreground">{formatDate(p.scanned_at)}</TableCell>
                          <TableCell>{p.checkpoint_name ?? "—"}</TableCell>
                          <TableCell>{p.employee_name ?? "—"}</TableCell>
                          <TableCell>
                            <Badge variant={p.finding_status === "normal" ? "success" : p.finding_status === "anomaly" ? "warning" : "danger"}>{findingLabels[p.finding_status] ?? titleize(p.finding_status)}</Badge>
                            {p.note ? <div className="mt-1 text-xs text-muted-foreground">{p.note}</div> : null}
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </div>
              </>
            ) : <EmptyState kind="no_data" title="Belum ada patroli" description="Hasil pemindaian dari titik patroli akan tampil setelah diterima server." />}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2"><ShieldAlert className="size-4" /> Kejadian SOS</CardTitle>
            <CardDescription>Kejadian darurat terbaru dalam cakupan Anda.</CardDescription>
          </CardHeader>
          <CardContent>
            {data.recent_sos.length ? (
              <>
                <div className="mobile-operations space-y-2">
                  {data.recent_sos.map((s) => (
                    <div key={s.id} className="flex items-start justify-between gap-2 rounded-md border p-3">
                      <div>
                        <p className="font-medium">{s.employee_name ?? "Petugas"}</p>
                        <p className="text-xs text-muted-foreground">{s.office_name ?? "Tanpa lokasi"} · {formatDate(s.triggered_at)}</p>
                      </div>
                      <Badge variant={s.status === "open" ? "danger" : "secondary"}>{s.status === "open" ? "Terbuka" : titleize(s.status)}</Badge>
                    </div>
                  ))}
                </div>
                <div className="desktop-operations">
                  <Table>
                    <TableHeader><TableRow><TableHead>Waktu</TableHead><TableHead>Petugas</TableHead><TableHead>Lokasi</TableHead><TableHead>Status</TableHead></TableRow></TableHeader>
                    <TableBody>
                      {data.recent_sos.map((s) => (
                        <TableRow key={s.id}>
                          <TableCell className="text-xs text-muted-foreground">{formatDate(s.triggered_at)}</TableCell>
                          <TableCell>{s.employee_name ?? "—"}</TableCell>
                          <TableCell>{s.office_name ?? "—"}</TableCell>
                          <TableCell><Badge variant={s.status === "open" ? "danger" : "secondary"}>{s.status === "open" ? "Terbuka" : titleize(s.status)}</Badge></TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </div>
              </>
            ) : <EmptyState kind="no_data" title="Tidak ada SOS" description="Kejadian darurat dalam cakupan akan tampil di sini." />}
          </CardContent>
        </Card>
      </div>
    </section>
  );
}
