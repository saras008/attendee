"use client";

import { useSession } from "@/hooks/use-session";
import { useReportScope } from "./shared";
import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  BadgeCheck,
  ClipboardCheck,
  Eye,
  Users,
} from "lucide-react";
import {
  LineChart,
  Line,
  ResponsiveContainer,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
} from "recharts";
import { useMemo, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Alert, EmptyState, LoadingBlock } from "@/components/ui/feedback";
import { api, ApiError } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import type {
  DashboardSummaryData,
  SummarySiteAttendance,
} from "@/lib/api/types";
import {
  clockIn,
  dateLabel,
  DEFAULT_TIMEZONE,
  timestampIn,
  zoneLabel,
} from "@/lib/timezone";
import { cn } from "@/lib/utils";

import { KpiGrid, TONE_CLASS, type Kpi, type Tone } from "./shared";

export type MonitoringFilters = {
  organizationId: string;
  officeId: string;
  serviceLine: string;
  days: number;
  targetDate: string;
};

type ServiceLine = "security" | "cleaning" | "manpower";

const SERVICE_LABELS: Record<ServiceLine, string> = {
  security: "Security",
  cleaning: "Cleaning",
  manpower: "Manpower",
};

type ServiceMetric = {
  coverage_pct: number | null;
  service_line: ServiceLine;
  scheduled_count: number;
  on_duty_count: number;
  late_count: number;
  patrol_scan_count_today: number;
  cleaning_checklist_submission_count_today: number;
  cleaning_open_issue_count: number;
  security_incident_count_today: number;
};

type ClientOverview = {
  summary: {
    generated_at: string;
    site_count: number;
    on_duty_count: number;
    expected_count: number;
    late_count: number;
    incident_count: number;
  };
  service_metrics: ServiceMetric[];
  on_duty: {
    employee_id: string;
    employee_name: string;
    employee_code: string | null;
    service_line: ServiceLine | null;
    post_name: string | null;
    office_id: string;
    office_name: string;
    check_in_at: string | null;
    status: string;
    late: boolean;
    evidence_available: boolean;
  }[];
  roster: {
    id: string;
    office_id: string;
    office_name: string;
    service_line: ServiceLine;
    post_name: string;
    employee_name: string;
    planned_start: string;
    status: string;
  }[];
  patrol_logs: {
    id: string;
    time: string;
    office_id: string;
    office_name: string;
    location: string | null;
    status: string;
    detail: string;
    resolution: string | null;
  }[];
};

type ClientRow = {
  id: string;
  title: string;
  subtitle: string;
  site: string;
  siteId: string;
  category: "Kehadiran" | "Jadwal" | "Patroli";
  serviceLine: ServiceLine | null;
  time: string;
  status: string;
  tone: Tone;
  evidenceAvailable: boolean;
  detail: string;
};

const clientClock = clockIn(DEFAULT_TIMEZONE);

function formatTime(value: string | null): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return clientClock.format(date);
}

function toneForStatus(status: string, late = false): Tone {
  const value = status.toLowerCase();
  if (late || value.includes("terlambat") || value.includes("late"))
    return "warning";
  if (
    value.includes("insiden") ||
    value.includes("incident") ||
    value.includes("open")
  )
    return "danger";
  if (value.includes("temuan")) return "warning";
  return "success";
}

function basisLabel(basis: string | undefined): string {
  if (basis === "staffing_target") return "Dari kebutuhan personel";
  if (basis === "mixed") return "Target personel & shift berjalan";
  return "Perkiraan dari shift berjalan";
}

function buildClientRows(overview: ClientOverview): ClientRow[] {
  const rows: ClientRow[] = [];
  for (const item of overview.on_duty) {
    rows.push({
      id: `attendance-${item.employee_id}`,
      title: item.employee_name,
      subtitle: item.post_name ?? item.employee_code ?? "Kehadiran",
      site: item.office_name,
      siteId: item.office_id,
      category: "Kehadiran",
      serviceLine: item.service_line,
      time: formatTime(item.check_in_at),
      status: item.late ? "Terlambat" : item.status,
      tone: toneForStatus(item.status, item.late),
      evidenceAvailable: item.evidence_available,
      detail: `Absensi ${item.employee_name} di ${item.office_name}${item.check_in_at ? ` · ${formatTime(item.check_in_at)} ${zoneLabel(DEFAULT_TIMEZONE)}` : ""}.`,
    });
  }
  for (const item of overview.roster) {
    rows.push({
      id: `roster-${item.id}`,
      title: item.post_name,
      subtitle: item.employee_name,
      site: item.office_name,
      siteId: item.office_id,
      category: "Jadwal",
      serviceLine: item.service_line,
      time: formatTime(item.planned_start),
      status: item.status,
      tone: toneForStatus(item.status),
      evidenceAvailable: false,
      detail: `Jadwal ${item.post_name} · ${item.employee_name} · ${item.office_name}.`,
    });
  }
  for (const item of overview.patrol_logs) {
    rows.push({
      id: `patrol-${item.id}`,
      title: item.location ?? item.detail,
      subtitle: item.office_name,
      site: item.office_name,
      siteId: item.office_id,
      category: "Patroli",
      serviceLine: "security",
      time: formatTime(item.time),
      status: item.status,
      tone: toneForStatus(item.status),
      evidenceAvailable: false,
      detail: item.resolution
        ? `${item.detail} · ${item.resolution}`
        : item.detail,
    });
  }
  return rows;
}

const displayDay = (value: string) =>
  dateLabel(value, { day: "numeric", month: "long", year: "numeric" });
const pct = (value?: number | null) =>
  value == null ? "—" : value.toLocaleString("id-ID") + "%";

function grade(site: SummarySiteAttendance) {
  if (site.coverage_pct == null)
    return { label: "Belum tersedia", tone: "primary" } as const;
  if (site.coverage_pct < 90)
    return { label: "Kritis", tone: "danger" } as const;
  if (site.coverage_pct < 100)
    return { label: "Perhatian", tone: "warning" } as const;
  return { label: "Terpenuhi", tone: "success" } as const;
}

function MonitoringCharts({
  data,
  sites,
}: {
  data: DashboardSummaryData;
  sites: SummarySiteAttendance[];
}) {
  const trend = data.attendance ?? [];
  const max = Math.max(
    1,
    ...sites.map((site) => Math.max(site.need, site.filled)),
  );
  const roster = data.roster;
  const parts = roster
    ? ([
        ["Hadir", roster.present, "#047857"],
        ["Perlu tinjauan", roster.pending_review, "#d97706"],
        ["Izin", roster.on_leave, "#6366f1"],
        ["Belum mulai", roster.not_started, "#94a3b8"],
        ["Belum check-in", roster.not_checked_in, "#0284c7"],
        ["Alpa", roster.absent, "#be123c"],
      ] as const)
    : [];
  let offset = 0;
  const stops = parts.map(([, count, color]) => {
    const start = offset;
    offset += (count * 100) / (roster?.scheduled || 1);
    return color + " " + start + "% " + offset + "%";
  });
  return (
    <section
      aria-label="Analisis operasional"
      className="grid gap-4 lg:grid-cols-2"
    >
      <Card className="min-w-0 p-5">
        <h2 className="font-semibold">Tren pemenuhan harian</h2>
        <p className="mb-4 text-xs text-muted-foreground">
          Kehadiran terhadap jadwal · {trend.length} hari · hari ini dapat
          berubah
        </p>
        {trend.some((d) => d.coverage_pct != null) ? (
          <div
            className="h-44"
            role="img"
            aria-label={trend
              .map((d) => d.date + " " + pct(d.coverage_pct))
              .join(", ")}
          >
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={trend}>
                <CartesianGrid vertical={false} strokeDasharray="3 4" />
                <XAxis
                  dataKey="date"
                  tickFormatter={(v) =>
                    v.slice(5).split("-").reverse().join("/")
                  }
                  fontSize={11}
                />
                <YAxis domain={[0, 100]} unit="%" width={42} fontSize={11} />
                <Tooltip />
                <Line
                  name="Pemenuhan"
                  unit="%"
                  dataKey="coverage_pct"
                  stroke="#047857"
                  strokeWidth={2}
                  dot={{ r: 3 }}
                  isAnimationActive={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        ) : (
          <p className="text-sm text-muted-foreground">
            Belum ada jadwal untuk menghitung tren.
          </p>
        )}
      </Card>
      <Card className="min-w-0 p-5">
        <h2 className="font-semibold">Status penugasan</h2>
        <p className="text-xs text-muted-foreground">
          Seluruh shift pada {displayDay(data.snapshot_date)}
        </p>
        {roster?.scheduled ? (
          <div className="mt-5 flex flex-wrap items-center gap-6">
            <div
              className="grid size-32 place-items-center rounded-full"
              style={{ background: "conic-gradient(" + stops.join(",") + ")" }}
            >
              <span className="grid size-24 place-items-center rounded-full bg-card text-xl font-semibold">
                {roster.scheduled}
              </span>
            </div>
            <ul className="min-w-36 flex-1 space-y-1 text-sm">
              {parts.map(([label, count, color]) => (
                <li className="flex items-center gap-2" key={label}>
                  <span
                    className="size-2 rounded-full"
                    style={{ background: color }}
                  />
                  {label}
                  <strong className="ml-auto">{count}</strong>
                </li>
              ))}
            </ul>
          </div>
        ) : (
          <p className="mt-4 text-sm text-muted-foreground">
            Belum ada penugasan.
          </p>
        )}
      </Card>
      {sites.length > 0 && (
        <Card className="min-w-0 p-5 lg:col-span-2">
          <h2 className="mb-3 font-semibold">
            Terisi dan kebutuhan per lokasi
          </h2>
          <div className="max-h-52 space-y-3 overflow-y-auto">
            {sites.map((site) => (
              <div
                key={site.id}
                className="grid grid-cols-[minmax(0,1fr)_2fr_auto] items-center gap-3 text-sm"
              >
                <span className="break-words">{site.name}</span>
                <div className="space-y-1" aria-hidden="true">
                  <div
                    className="h-2 rounded bg-emerald-600"
                    style={{ width: (site.filled / max) * 100 + "%" }}
                  />
                  <div
                    className="h-2 rounded bg-slate-300"
                    style={{ width: (site.need / max) * 100 + "%" }}
                  />
                </div>
                <span>
                  {site.filled} / {site.need || "—"}
                </span>
              </div>
            ))}
          </div>
        </Card>
      )}
    </section>
  );
}

function InternalMonitoring({ filters }: { filters: MonitoringFilters }) {
  const [siteId, setSiteId] = useState("");
  const [metric, setMetric] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const scope = useReportScope();
  const query = useQuery({
    queryKey: [
      "reports",
      scope,
      "monitoring-summary",
      filters.organizationId,
      filters.officeId,
      filters.serviceLine,
      filters.days,
      filters.targetDate,
    ],
    queryFn: () =>
      api.get<DashboardSummaryData>(endpoints.dashboard.summary, {
        params: {
          sections: "live,trends",
          days: filters.days,
          organization_id: filters.organizationId || undefined,
          office_id: filters.officeId || undefined,
          service_line: filters.serviceLine || undefined,
          target_date: filters.targetDate || undefined,
        },
      }),
    refetchOnWindowFocus: false,
    refetchInterval: (q) => (q.state.data?.is_historical ? false : 30_000),
  });

  const data = query.data;
  const historical = data?.is_historical;
  const final = data?.final_day;
  const run = data?.running_shift;
  const basis = historical ? "Berdasarkan jadwal" : basisLabel(run?.basis);
  const rate = historical
    ? final?.coverage_pct
    : data?.kpis?.pemenuhan_shift_berjalan;
  const need = historical ? final?.scheduled : run?.need;
  const filled = historical ? final?.filled : run?.filled;
  const shortfall = historical ? final?.shortfall : run?.shortfall;
  const sites = [...(data?.site_attendance ?? [])].sort(
    (a, b) =>
      (a.coverage_pct ?? 101) - (b.coverage_pct ?? 101) ||
      b.shortfall - a.shortfall,
  );
  const current = sites.find((site) => site.id === siteId);
  const selected = current
    ? {
        site: current,
        alerts: data?.alerts.filter((a) => a.office_id === current.id) ?? [],
      }
    : null;
  const visible = sites.filter(
    (site) =>
      site.name.toLowerCase().includes(search.trim().toLowerCase()) &&
      (metric === "short"
        ? site.shortfall > 0
        : metric === "pending"
          ? site.pending_review > 0
          : metric === "overdue"
            ? !!site.overdue
            : metric === "filled"
              ? site.filled > 0
              : true),
  );
  const pages = Math.max(1, Math.ceil(visible.length / 10));
  const active = Math.min(page, pages);
  function narrow(key: string) {
    setMetric(key);
    setPage(1);
    setSearch("");
    document.getElementById("report-sites")?.focus();
  }
  const kpis: Kpi[] = [
    {
      label: historical ? "Pemenuhan harian" : "Pemenuhan shift berjalan",
      value: pct(rate),
      sub: need
        ? filled + " dari " + need + " kebutuhan"
        : "Dasar hitung belum tersedia",
      icon: BadgeCheck,
      tone: rate == null ? "primary" : rate >= 100 ? "success" : "warning",
      onClick: () => narrow(""),
    },
    {
      label: "Kekurangan personel",
      value: need ? String(shortfall) : "—",
      sub:
        sites.filter((site) => site.shortfall > 0).length + " lokasi terdampak",
      icon: AlertTriangle,
      tone: shortfall ? "warning" : "primary",
      onClick: () => narrow("short"),
    },
    {
      label: historical ? "Hadir tercatat" : "Belum check-in",
      value: String(
        historical ? (filled ?? "—") : (data?.kpis?.belum_check_in ?? "—"),
      ),
      sub: historical
        ? (data?.snapshot_date ?? "")
        : `Belum masuk pada shift berjalan; bukan alpa${
            data?.kpis?.belum_check_in_melewati_toleransi != null
              ? ` · ${data.kpis.belum_check_in_melewati_toleransi} melewati toleransi`
              : ""
          }`,
      icon: Users,
      tone: "primary",
      onClick: () => narrow(historical ? "filled" : "overdue"),
    },
    {
      label: "Perlu tinjauan",
      value: String(
        historical
          ? (final?.pending_review ?? "—")
          : (run?.pending_review ?? "—"),
      ),
      sub: historical ? "Menunggu verifikasi" : "Pada shift aktif",
      icon: ClipboardCheck,
      tone: "warning",
      onClick: () => narrow("pending"),
    },
  ];

  return (
    <div className="space-y-5">
      {query.isError ? (
        <Alert variant="destructive">
          {query.error instanceof ApiError
            ? query.error.message
            : "Data pemenuhan shift tidak dapat dimuat."}
          <Button variant="outline" onClick={() => void query.refetch()}>
            Coba lagi
          </Button>
        </Alert>
      ) : null}
      {query.isPending ? (
        <LoadingBlock label="Memuat pemenuhan shift berjalan..." />
      ) : null}

      {data ? (
        <>
          <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
            <strong>
              {historical ? "Riwayat" : "Hari ini"} ·{" "}
              {displayDay(data.snapshot_date)} · {data.snapshot_timezone}
            </strong>
            <Button
              variant="outline"
              size="sm"
              disabled={query.isFetching}
              onClick={() => void query.refetch()}
            >
              Muat ulang ·{" "}
              {timestampIn(data.snapshot_timezone, {
                hour: "2-digit",
                minute: "2-digit",
              }).format(new Date(data.generated_at))}
            </Button>
          </div>
          <KpiGrid kpis={kpis} />
          <MonitoringCharts data={data} sites={sites} />

          <Card className="rounded-md border-slate-200 shadow-sm">
            <CardContent className="space-y-3 p-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="font-headline text-base font-semibold">
                  Pemenuhan per lokasi operasional
                </h2>
                <p className="text-xs text-muted-foreground">
                  {basis} · zona waktu{" "}
                  {data.running_shift?.timezone ?? data.snapshot_timezone}
                </p>
              </div>
              <div
                id="report-sites"
                tabIndex={-1}
                className="flex flex-wrap items-center gap-3 text-sm"
              >
                <input
                  aria-label="Cari lokasi"
                  placeholder="Cari lokasi"
                  value={search}
                  className="max-w-full rounded border bg-background p-2"
                  onChange={(e) => {
                    setSearch(e.target.value);
                    setPage(1);
                  }}
                />
                {metric && (
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => narrow("")}
                  >
                    Semua lokasi
                  </Button>
                )}
                <span>{visible.length} lokasi</span>
                {pages > 1 && (
                  <>
                    <Button
                      size="sm"
                      disabled={active === 1}
                      onClick={() => setPage(active - 1)}
                    >
                      Sebelumnya
                    </Button>
                    {active} / {pages}
                    <Button
                      size="sm"
                      disabled={active === pages}
                      onClick={() => setPage(active + 1)}
                    >
                      Berikutnya
                    </Button>
                  </>
                )}
              </div>
              {visible.length ? (
                <>
                  <div className="space-y-2 sm:hidden">
                    {visible
                      .slice((active - 1) * 10, active * 10)
                      .map((site) => (
                        <button
                          key={site.id}
                          type="button"
                          className="block w-full rounded-md border p-3 text-left text-sm"
                          aria-label={`Buka lokasi ${site.name}`}
                          onClick={() => setSiteId(site.id)}
                        >
                          <span className="flex items-start justify-between gap-2">
                            <strong>{site.name}</strong>
                            <span
                              className={cn(
                                "shrink-0 rounded px-2 text-xs",
                                TONE_CLASS[grade(site).tone].chip,
                              )}
                            >
                              {grade(site).label}
                            </span>
                          </span>
                          <span className="mt-2 block">
                            {pct(site.coverage_pct)} · {site.filled} dari{" "}
                            {site.need || "—"} terisi
                          </span>
                          <span className="text-xs text-muted-foreground">
                            Kekurangan {site.need ? site.shortfall : "—"} ·
                            Lihat detail
                          </span>
                        </button>
                      ))}
                  </div>
                  <div className="hidden w-full overflow-x-auto sm:block">
                    <table className="w-full min-w-[760px] text-left text-sm [&_th]:pr-4 [&_td]:pr-4">
                      <caption className="sr-only">
                        Persentase per lokasi operasional
                      </caption>
                      <thead>
                        <tr className="border-b text-xs text-muted-foreground">
                          <th scope="col" className="pb-2 font-medium">
                            Lokasi operasional
                          </th>
                          <th scope="col" className="pb-2 font-medium">
                            Kebutuhan
                          </th>
                          <th scope="col" className="pb-2 font-medium">
                            Terisi
                          </th>
                          <th scope="col" className="pb-2 font-medium">
                            Kekurangan
                          </th>
                          <th scope="col" className="pb-2 font-medium">
                            Pemenuhan
                          </th>
                          <th scope="col" className="pb-2 font-medium">
                            Status
                          </th>
                          <th scope="col" className="pb-2 font-medium">
                            Aksi
                          </th>
                        </tr>
                      </thead>
                      <tbody className="divide-y">
                        {visible
                          .slice((active - 1) * 10, active * 10)
                          .map((site) => (
                            <tr key={site.id}>
                              <td className="py-3 font-medium">{site.name}</td>
                              <td className="py-3 tabular-nums">{site.need}</td>
                              <td className="py-3 tabular-nums">
                                {site.filled}
                              </td>
                              <td className="py-3 tabular-nums">
                                {site.shortfall}
                              </td>
                              <td className="py-3 tabular-nums">
                                {pct(site.coverage_pct)}
                              </td>
                              <td className="py-3">
                                <span
                                  className={cn(
                                    "rounded-full px-2 py-0.5 text-xs",
                                    TONE_CLASS[grade(site).tone].chip,
                                  )}
                                >
                                  {grade(site).label}
                                </span>
                              </td>
                              <td className="py-3 text-right">
                                <Button
                                  size="sm"
                                  variant="outline"
                                  aria-label={`Detail ${site.name}`}
                                  onClick={() => setSiteId(site.id)}
                                >
                                  <Eye aria-hidden="true" />
                                  Detail
                                </Button>
                              </td>
                            </tr>
                          ))}
                      </tbody>
                    </table>
                  </div>
                </>
              ) : (
                <EmptyState
                  title="Belum ada lokasi operasional"
                  description="Tidak ada lokasi dalam cakupan filter saat ini."
                />
              )}
            </CardContent>
          </Card>

          {data.alerts.length ? (
            <Card className="rounded-md border-slate-200 shadow-sm">
              <CardContent className="space-y-2 p-5">
                <h2 className="font-headline text-base font-semibold">
                  Peringatan operasional
                </h2>
                <ul className="space-y-2 text-sm">
                  {data.alerts.map((alert) => (
                    <li
                      key={alert.id}
                      className="flex flex-wrap items-center gap-2"
                    >
                      <Badge
                        variant={
                          alert.severity === "kritis" ||
                          alert.severity === "tinggi"
                            ? "danger"
                            : "warning"
                        }
                      >
                        {alert.severity}
                      </Badge>
                      <span className="font-medium">{alert.title}</span>
                      {alert.detail ? (
                        <span className="text-xs text-muted-foreground">
                          {alert.detail}
                        </span>
                      ) : null}
                    </li>
                  ))}
                </ul>
              </CardContent>
            </Card>
          ) : null}
        </>
      ) : null}

      <Dialog
        open={selected !== null}
        onOpenChange={(open) => !open && setSiteId("")}
      >
        <DialogContent className="left-auto right-0 top-0 h-dvh max-h-dvh w-full translate-x-0 translate-y-0 content-start rounded-none sm:max-w-lg">
          <DialogHeader>
            <DialogTitle>
              {selected?.site.name ?? "Detail lokasi operasional"}
            </DialogTitle>
            <DialogDescription>
              {selected?.site.status_label ?? ""}
            </DialogDescription>
          </DialogHeader>
          <dl className="grid grid-cols-2 gap-3 text-sm">
            <div>
              <dt className="text-xs text-muted-foreground">Kebutuhan</dt>
              <dd>{selected?.site.need ?? "—"}</dd>
            </div>
            <div>
              <dt className="text-xs text-muted-foreground">Terisi</dt>
              <dd>{selected?.site.filled ?? "—"}</dd>
            </div>
            <div>
              <dt className="text-xs text-muted-foreground">Kekurangan</dt>
              <dd>{selected?.site.shortfall ?? "—"}</dd>
            </div>
            <div>
              <dt className="text-xs text-muted-foreground">
                Dasar perhitungan
              </dt>
              <dd>{historical ? basis : basisLabel(selected?.site.basis)}</dd>
            </div>
            <div>
              <dt className="text-xs text-muted-foreground">Hadir</dt>
              <dd>
                {selected ? selected.site.present + selected.site.late : "—"}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-muted-foreground">Perlu tinjauan</dt>
              <dd>{selected?.site.pending_review ?? "—"}</dd>
            </div>
          </dl>
          {selected?.alerts.length ? (
            <ul className="list-disc space-y-1 pl-5 text-xs text-muted-foreground">
              {selected.alerts.map((alert) => (
                <li key={alert.id}>
                  {alert.title}
                  {alert.detail ? ` — ${alert.detail}` : ""}
                </li>
              ))}
            </ul>
          ) : null}
          {current && (
            <SiteRoster
              filters={filters}
              siteId={current.id}
              historical={!!historical}
            />
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}

function SiteRoster({
  filters,
  siteId,
  historical,
}: {
  filters: MonitoringFilters;
  siteId: string;
  historical: boolean;
}) {
  const [page, setPage] = useState(1);
  const scope = useReportScope();
  const query = useQuery({
    queryKey: ["reports", scope, "detail", siteId, filters, page],
    queryFn: () =>
      api.get<DashboardSummaryData>(endpoints.dashboard.summary, {
        params: {
          sections: "live,trends",
          days: filters.days,
          office_id: siteId,
          roster_page: page,
          target_date: filters.targetDate || undefined,
          organization_id: filters.organizationId || undefined,
          service_line: filters.serviceLine || undefined,
        },
      }),
    refetchInterval: historical ? false : 30000,
  });
  const showRoster =
    useSession().session?.permissions.permissions["reports.personal_detail"];
  const labels: Record<string, string> = {
    present: "Hadir",
    on_leave: "Izin",
    pending_review: "Perlu tinjauan",
    not_started: "Belum mulai",
    absent: "Alpa",
    not_checked_in: "Belum check-in",
  };
  const rows =
    query.data?.roster_rows?.filter((row) => row.office_id === siteId) ?? [];
  return (
    <section className="space-y-3 text-sm">
      <details>
        <summary className="cursor-pointer font-semibold">
          Riwayat pemenuhan · {filters.days} hari
        </summary>
        {query.data?.attendance?.map((day) => (
          <div className="flex justify-between border-b py-1" key={day.date}>
            <span>{displayDay(day.date)}</span>
            <span>{pct(day.coverage_pct)}</span>
          </div>
        ))}
      </details>
      {showRoster && (
        <>
          {" "}
          <h3 className="font-semibold">Personel dan jadwal</h3>
          {query.isError ? (
            <button onClick={() => void query.refetch()}>
              Gagal memuat. Coba lagi
            </button>
          ) : query.isPending ? (
            "Memuat jadwal…"
          ) : !rows.length ? (
            "Belum ada jadwal."
          ) : null}
          {rows.map((row, i) => {
            const time = (value: string) =>
              timestampIn(row.timezone, {
                day: "numeric",
                month: "short",
                hour: "2-digit",
                minute: "2-digit",
              }).format(new Date(value));
            return (
              <div key={i} className="border-t pt-2">
                <strong>{row.employee_name}</strong> ·{" "}
                {labels[row.status] ?? row.status}
                <p className="text-xs text-muted-foreground">
                  {time(row.starts_at)} – {time(row.ends_at)} · {row.timezone}
                </p>
              </div>
            );
          })}
          {page > 1 && (
            <Button onClick={() => setPage(page - 1)}>Sebelumnya</Button>
          )}
          {page < (query.data?.roster_pages ?? 0) && (
            <Button onClick={() => setPage(page + 1)}>Berikutnya</Button>
          )}
        </>
      )}{" "}
    </section>
  );
}

function ContractMonitoring({
  officeId,
  allowDetails,
}: {
  officeId: string;
  allowDetails: boolean;
}) {
  const [selected, setSelected] = useState<ClientRow | null>(null);

  const scope = useReportScope();
  const query = useQuery({
    queryKey: ["reports", scope, "monitoring-contract", officeId],
    queryFn: () =>
      api.get<ClientOverview>(endpoints.reports.clientPortalOverview, {
        params: { office_id: officeId || undefined },
      }),
    refetchInterval: 30_000,
  });

  const overview = query.data;
  const rows = useMemo(
    () => (overview && allowDetails ? buildClientRows(overview) : []),
    [overview, allowDetails],
  );
  const summary = overview?.summary;
  const metrics = overview?.service_metrics ?? [];
  const activities = metrics.reduce(
    (total, item) =>
      total +
      item.patrol_scan_count_today +
      item.cleaning_checklist_submission_count_today,
    0,
  );
  const findings =
    (summary?.incident_count ?? 0) +
    metrics.reduce((total, item) => total + item.cleaning_open_issue_count, 0);
  const kpis: Kpi[] = [
    {
      label: "Personel bertugas",
      value: summary
        ? `${summary.on_duty_count} / ${summary.expected_count}`
        : "—",
      sub: `${summary?.site_count ?? 0} lokasi operasional dalam kontrak`,
      icon: Users,
      tone: "primary",
    },
    {
      label: "Kehadiran tercatat",
      value: summary ? String(summary.on_duty_count) : "—",
      sub: `${summary?.late_count ?? 0} terlambat`,
      icon: BadgeCheck,
      tone: "success",
    },
    {
      label: "Aktivitas hari ini",
      value: summary ? String(activities) : "—",
      sub: "Checklist & patroli terverifikasi",
      icon: ClipboardCheck,
      tone: "primary",
    },
    {
      label: "Insiden & temuan",
      value: summary ? String(findings) : "—",
      sub: "Sesuai kontrak layanan aktif",
      icon: AlertTriangle,
      tone: findings > 0 ? "warning" : "success",
    },
  ];

  return (
    <div className="space-y-5">
      {query.isError ? (
        <Alert variant="destructive">
          {query.error instanceof ApiError
            ? query.error.message
            : "Data monitoring kontrak tidak dapat dimuat."}
        </Alert>
      ) : null}
      {query.isPending ? (
        <LoadingBlock label="Memuat monitoring kontrak..." />
      ) : null}

      {overview ? (
        <>
          <Button variant="outline" onClick={() => void query.refetch()}>
            Muat ulang ·{" "}
            {timestampIn(DEFAULT_TIMEZONE, {
              hour: "2-digit",
              minute: "2-digit",
            }).format(new Date(overview.summary.generated_at))}
          </Button>
          <KpiGrid kpis={kpis} label="Ringkasan KPI Monitoring Kontrak" />
          {allowDetails && (
            <Card className="rounded-md border-slate-200 shadow-sm">
              <CardContent className="space-y-4 p-5">
                <h2 className="font-headline text-base font-semibold">
                  Aktivitas operasional
                </h2>
                {rows.length ? (
                  <div className="w-full overflow-x-auto">
                    <table className="w-full min-w-[760px] text-left text-sm [&_th]:pr-4 [&_td]:pr-4">
                      <caption className="sr-only">
                        Aktivitas operasional dalam kontrak aktif
                      </caption>
                      <thead>
                        <tr className="border-b text-xs text-muted-foreground">
                          <th scope="col" className="pb-2 font-medium">
                            Kegiatan
                          </th>
                          <th scope="col" className="pb-2 font-medium">
                            Lokasi operasional
                          </th>
                          <th scope="col" className="pb-2 font-medium">
                            Aktivitas
                          </th>
                          <th scope="col" className="pb-2 font-medium">
                            Lini layanan
                          </th>
                          <th scope="col" className="pb-2 font-medium">
                            Waktu
                          </th>
                          <th scope="col" className="pb-2 font-medium">
                            Status
                          </th>
                          <th scope="col" className="pb-2 font-medium">
                            Aksi
                          </th>
                        </tr>
                      </thead>
                      <tbody className="divide-y">
                        {rows.map((row) => (
                          <tr key={row.id}>
                            <td className="py-3">
                              <p className="font-medium">{row.title}</p>
                              <p className="text-xs text-muted-foreground">
                                {row.subtitle}
                              </p>
                            </td>
                            <td className="py-3 text-xs">{row.site}</td>
                            <td className="py-3 text-xs">{row.category}</td>
                            <td className="py-3 text-xs">
                              {row.serviceLine
                                ? SERVICE_LABELS[row.serviceLine]
                                : "—"}
                            </td>
                            <td className="py-3 font-mono text-xs tabular-nums">
                              {row.time}
                            </td>
                            <td className="py-3">
                              <span
                                className={cn(
                                  "rounded-full px-2 py-0.5 text-xs",
                                  TONE_CLASS[row.tone].chip,
                                )}
                              >
                                {row.status}
                              </span>
                            </td>
                            <td className="py-3 text-right">
                              <Button
                                size="sm"
                                variant="outline"
                                aria-label={`Detail ${row.title}`}
                                onClick={() => setSelected(row)}
                              >
                                <Eye aria-hidden="true" />
                                Detail
                              </Button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <EmptyState
                    title="Belum ada aktivitas"
                    description="Tidak ada aktivitas dalam cakupan kontrak aktif saat ini."
                  />
                )}
              </CardContent>
            </Card>
          )}

          {metrics.length ? (
            <Card className="rounded-md border-slate-200 shadow-sm">
              <CardContent className="space-y-3 p-5">
                <h2 className="font-headline text-base font-semibold">
                  Ringkasan layanan
                </h2>
                {metrics.map((metric) => {
                  const onDuty = metric.coverage_pct;
                  return (
                    <div
                      key={metric.service_line}
                      className="flex flex-wrap items-center gap-4"
                    >
                      <span className="w-28 text-sm font-medium">
                        {SERVICE_LABELS[metric.service_line]}
                      </span>
                      <div className="h-2 flex-1 rounded-full bg-slate-100">
                        <div
                          className="h-2 rounded-full bg-blue-600"
                          style={{ width: `${onDuty ?? 0}%` }}
                        />
                      </div>
                      <span className="w-12 text-right font-mono text-xs tabular-nums">
                        {pct(onDuty)}
                      </span>
                      <span className="w-40 text-right text-xs text-muted-foreground">
                        {metric.patrol_scan_count_today} patroli ·{" "}
                        {metric.cleaning_checklist_submission_count_today}{" "}
                        checklist
                      </span>
                    </div>
                  );
                })}
              </CardContent>
            </Card>
          ) : null}
        </>
      ) : null}

      <Dialog
        open={selected !== null}
        onOpenChange={(open) => !open && setSelected(null)}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{selected?.title ?? "Detail aktivitas"}</DialogTitle>
            <DialogDescription>{selected?.detail ?? ""}</DialogDescription>
          </DialogHeader>
          <dl className="grid grid-cols-2 gap-3 text-sm">
            <div>
              <dt className="text-xs text-muted-foreground">
                Lokasi operasional
              </dt>
              <dd>{selected?.site ?? "—"}</dd>
            </div>
            <div>
              <dt className="text-xs text-muted-foreground">Lini layanan</dt>
              <dd>
                {selected?.serviceLine
                  ? SERVICE_LABELS[selected.serviceLine]
                  : "—"}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-muted-foreground">Petugas</dt>
              <dd>{selected?.subtitle ?? "—"}</dd>
            </div>
            <div>
              <dt className="text-xs text-muted-foreground">Status</dt>
              <dd>{selected?.status ?? "—"}</dd>
            </div>
          </dl>
          {selected?.evidenceAvailable ? (
            <p className="text-xs text-emerald-700">
              Bukti foto tersedia di data absensi.
            </p>
          ) : null}
        </DialogContent>
      </Dialog>
    </div>
  );
}

export function MonitoringView({
  allowDetails,
  source,
  filters,
}: {
  allowDetails: boolean;
  source: "summary" | "client_portal";
  filters: MonitoringFilters;
}) {
  if (source === "client_portal")
    return (
      <ContractMonitoring
        allowDetails={allowDetails}
        officeId={filters.officeId}
      />
    );
  return <InternalMonitoring filters={filters} />;
}
