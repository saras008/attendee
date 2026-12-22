"use client";

import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  BadgeCheck,
  ClipboardCheck,
  Eye,
  Users,
  type LucideIcon,
} from "lucide-react";
import { useMemo, useState } from "react";

import { PageHeader } from "@/components/shared/page-header";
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
import { Select } from "@/components/ui/select";
import { useSession } from "@/hooks/use-session";
import { api, ApiError } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import type { Office, Paginated } from "@/lib/api/types";
import { cn } from "@/lib/utils";

type Role = "portfolio" | "client" | "hr" | "pic";
type Category = "Semua" | "Kehadiran" | "Jadwal" | "Patroli";
type Tone = "success" | "warning" | "primary" | "danger";
type ServiceLine = "security" | "cleaning" | "manpower";

type MonitoringRow = {
  id: string;
  title: string;
  subtitle: string;
  site: string;
  siteId: string;
  category: Exclude<Category, "Semua">;
  serviceLine: ServiceLine | null;
  pic: string;
  time: string;
  status: string;
  tone: Tone;
  evidenceAvailable: boolean;
  detail: string;
};

type ServiceMetric = {
  service_line: ServiceLine;
  scheduled_count: number;
  on_duty_count: number;
  late_count: number;
  patrol_scan_count_today: number;
  cleaning_checklist_submission_count_today: number;
  cleaning_open_issue_count: number;
  security_incident_count_today: number;
};

type Overview = {
  summary: {
    generated_at: string;
    site_count: number;
    on_duty_count: number;
    expected_count: number;
    late_count: number;
    incident_count: number;
  };
  services: { code: ServiceLine; label: string }[];
  service_metrics: ServiceMetric[];
  sites: { office_id: string; office_name: string; service_lines: ServiceLine[] }[];
  on_duty: {
    employee_id: string;
    employee_name: string;
    employee_code: string | null;
    service_line: ServiceLine | null;
    service_line_source?: "assignment" | "employee";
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
    employee_code: string | null;
    planned_start: string;
    planned_end: string;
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

const ROLE_CONTEXT: Record<Role, { label: string; description: string }> = {
  portfolio: {
    label: "Ringkasan Portfolio",
    description: "Gambaran lintas site dan jenis layanan untuk pengambilan keputusan.",
  },
  client: {
    label: "Client Pengguna Jasa",
    description: "Progres layanan sesuai kontrak aktif client Anda.",
  },
  hr: {
    label: "HR Operations",
    description: "Fokus pada kehadiran, pemenuhan shift, dan rasio personel aktif.",
  },
  pic: {
    label: "PIC / Supervisor",
    description: "Pantau checklist area, patroli titik, dan eskalasi tim lapangan.",
  },
};

const ROLE_OPTIONS: { value: Role; label: string }[] = [
  { value: "portfolio", label: "Ringkasan Portfolio" },
  { value: "client", label: "Client Pengguna Jasa" },
  { value: "hr", label: "HR" },
  { value: "pic", label: "PIC / Supervisor" },
];

const SERVICE_LABELS: Record<ServiceLine, string> = {
  security: "Security",
  cleaning: "Cleaning",
  manpower: "Manpower",
};

const CATEGORY_OPTIONS: Category[] = ["Semua", "Kehadiran", "Jadwal", "Patroli"];

const ROLE_CATEGORIES: Record<Role, Category[]> = {
  portfolio: CATEGORY_OPTIONS,
  client: CATEGORY_OPTIONS,
  hr: ["Kehadiran", "Jadwal"],
  pic: ["Jadwal", "Patroli"],
};

const TONE_CLASS: Record<Tone, { icon: string; chip: string }> = {
  success: { icon: "bg-emerald-600 text-white", chip: "bg-emerald-100 text-emerald-800" },
  warning: { icon: "bg-amber-500 text-white", chip: "bg-amber-100 text-amber-800" },
  primary: { icon: "bg-blue-100 text-blue-800", chip: "bg-blue-100 text-blue-800" },
  danger: { icon: "bg-red-500 text-white", chip: "bg-red-100 text-red-700" },
};

function rolesForSession(roles: string[]): Role[] {
  if (roles.includes("super_admin") || roles.includes("auditor")) {
    return ROLE_OPTIONS.map((option) => option.value);
  }
  if (roles.includes("client_viewer")) return ["client"];
  if (roles.includes("hr_admin")) return ["hr"];
  return ["pic"];
}

function formatTime(value: string | null): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleTimeString("id-ID", {
    timeZone: "Asia/Jakarta",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function toneForStatus(status: string, late = false): Tone {
  const value = status.toLowerCase();
  if (late || value.includes("terlambat") || value.includes("late")) return "warning";
  if (value.includes("insiden") || value.includes("incident") || value.includes("open")) return "danger";
  if (value.includes("temuan") || value.includes("anomaly")) return "warning";
  return "success";
}

function buildRows(overview: Overview): MonitoringRow[] {
  const rows: MonitoringRow[] = [];
  for (const item of overview.on_duty) {
    rows.push({
      id: `attendance-${item.employee_id}`,
      title: item.employee_name,
      subtitle: item.post_name ?? item.employee_code ?? "Kehadiran",
      site: item.office_name,
      siteId: item.office_id,
      category: "Kehadiran",
      serviceLine: item.service_line,
      pic: item.post_name ?? "—",
      time: formatTime(item.check_in_at),
      status: item.late ? "Terlambat" : item.status,
      tone: toneForStatus(item.status, item.late),
      evidenceAvailable: item.evidence_available,
      detail: `Absensi ${item.employee_name} di ${item.office_name}${item.check_in_at ? ` · ${formatTime(item.check_in_at)} WIB` : ""}.`
        + (item.service_line_source === "assignment" ? " Lini layanan mengikuti penugasan yang tercatat pada absensi ini." : ""),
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
      pic: item.employee_name,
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
      pic: item.detail,
      time: formatTime(item.time),
      status: item.status,
      tone: toneForStatus(item.status),
      evidenceAvailable: false,
      detail: item.resolution ? `${item.detail} · ${item.resolution}` : item.detail,
    });
  }

  return rows;
}

export default function ReportsPage() {
  const { session } = useSession();
  const allowedRoles = useMemo(
    () => rolesForSession(session?.permissions.roles ?? []),
    [session],
  );
  const [role, setRole] = useState<Role>(() => allowedRoles[0]);
  const [site, setSite] = useState("all");
  const [division, setDivision] = useState<"" | ServiceLine>("");
  const [category, setCategory] = useState<Category>("Semua");
  const [selected, setSelected] = useState<MonitoringRow | null>(null);

  const activeRole = allowedRoles.includes(role) ? role : allowedRoles[0];
  const visibleRoleOptions = ROLE_OPTIONS.filter((option) => allowedRoles.includes(option.value));
  const isPreviewingRole = allowedRoles.length > 1 && activeRole !== "portfolio";
  const categories = ROLE_CATEGORIES[activeRole];
  const activeCategory = categories.includes(category) ? category : categories[0];

  const query = useQuery({
    queryKey: ["monitoring-overview"],
    queryFn: () => api.get<Overview>("/client-portal/overview"),
    refetchInterval: 30_000,
  });

  const officesQuery = useQuery({
    queryKey: ["offices", "monitoring-options"],
    queryFn: () => api.get<Paginated<Office>>(endpoints.offices.list, {
      params: { page_size: 100 },
    }),
  });

  const overview = query.data;
  const rows = useMemo(() => (overview ? buildRows(overview) : []), [overview]);

  // Build a unique site list from both backend overview sites and all offices.
  // Overview sites carry contract service lines; all offices carry names.
  const siteMap = useMemo(() => {
    const sites = new Map<string, { name: string; serviceLines: ServiceLine[] }>();
    for (const office of officesQuery.data?.items ?? []) {
      sites.set(office.id, { name: office.name, serviceLines: [] });
    }
    for (const item of overview?.sites ?? []) {
      const existing = sites.get(item.office_id);
      if (existing) {
        existing.serviceLines = item.service_lines;
      } else {
        sites.set(item.office_id, { name: item.office_name, serviceLines: item.service_lines });
      }
    }
    return sites;
  }, [officesQuery.data, overview]);

  const siteOptions = useMemo(
    () => Array.from(siteMap.entries(), ([value, info]) => ({ value, label: info.name })),
    [siteMap],
  );

  const visibleRows = rows.filter((row) =>
    (activeCategory === "Semua" || row.category === activeCategory)
    && (site === "all" || row.siteId === site)
    && (!division || row.serviceLine === division),
  );

  const summary = overview?.summary;
  const metrics = overview?.service_metrics ?? [];
  const present = Math.max(
    0,
    (summary?.on_duty_count ?? 0) - (summary?.late_count ?? 0),
  );
  const attendanceRate = summary?.expected_count
    ? Math.min(100, Math.round((present * 100) / summary.expected_count))
    : 0;
  const activities = metrics.reduce(
    (total, item) =>
      total
      + item.patrol_scan_count_today
      + item.cleaning_checklist_submission_count_today,
    0,
  );
  const findings = (summary?.incident_count ?? 0)
    + metrics.reduce((total, item) => total + item.cleaning_open_issue_count, 0);

  const kpis: {
    label: string;
    value: string;
    sub: string;
    icon: LucideIcon;
    tone: Tone;
  }[] = [
    {
      label: "Kehadiran Tepat Waktu",
      value: summary ? `${attendanceRate}%` : "—",
      sub: summary
        ? `${present} dari ${summary.expected_count} personel`
        : "Menunggu data",
      icon: BadgeCheck,
      tone: attendanceRate >= 95 ? "success" : "warning",
    },
    {
      label: "Personel Bertugas",
      value: summary ? `${summary.on_duty_count} / ${summary.expected_count}` : "—",
      sub: `${summary?.site_count ?? 0} site aktif`,
      icon: Users,
      tone: "primary",
    },
    {
      label: "Aktivitas Hari Ini",
      value: summary ? String(activities) : "—",
      sub: "Checklist & patroli terverifikasi",
      icon: ClipboardCheck,
      tone: "primary",
    },
    {
      label: "Insiden & Temuan",
      value: summary ? String(findings) : "—",
      sub: `${summary?.late_count ?? 0} keterlambatan`,
      icon: AlertTriangle,
      tone: findings > 0 ? "warning" : "success",
    },
  ];

  return (
    <div className="space-y-5">
      <PageHeader
        title="Monitoring Operasional"
        description="Data operasional langsung dari backend, dibatasi oleh hak akses dan kontrak aktif Anda."
        actions={
          summary ? (
            <Badge variant="success">
              Diperbarui {formatTime(summary.generated_at)} WIB
            </Badge>
          ) : null
        }
      />

      {query.isError ? (
        <Alert variant="destructive">
          {query.error instanceof ApiError
            ? query.error.message
            : "Data monitoring tidak dapat dimuat."}
        </Alert>
      ) : null}

      {query.isPending ? <LoadingBlock label="Memuat monitoring..." /> : null}

      {overview ? (
        <>
          <Card className="rounded-md border-slate-200 shadow-sm">
            <CardContent className="flex flex-wrap items-center justify-between gap-4 p-4">
              <div className="flex flex-wrap items-center gap-3">
                {visibleRoleOptions.length > 1 ? (
                  <>
                    <span className="text-xs font-medium text-muted-foreground">
                      Tampilan Peran:
                    </span>
                    <div
                      role="tablist"
                      aria-label="Pilih Peran Monitoring"
                      className="inline-flex gap-1 rounded bg-muted p-1"
                    >
                      {visibleRoleOptions.map((option) => (
                        <button
                          key={option.value}
                          type="button"
                          role="tab"
                          aria-selected={activeRole === option.value}
                          onClick={() => {
                            setRole(option.value);
                            setCategory("Semua");
                          }}
                          className={cn(
                            "rounded px-4 py-1.5 text-sm font-medium transition-colors",
                            activeRole === option.value
                              ? "bg-background text-primary shadow-sm"
                              : "text-muted-foreground hover:text-foreground",
                          )}
                        >
                          {option.label}
                        </button>
                      ))}
                    </div>
                  </>
                ) : (
                  <Badge variant="info">
                    Tampilan: {ROLE_OPTIONS.find((option) => option.value === activeRole)?.label}
                  </Badge>
                )}
                {isPreviewingRole ? <Badge variant="warning">Pratinjau peran</Badge> : null}
              </div>

              <div className="flex flex-wrap items-center gap-3">
                <Select
                  aria-label="Pilih Site"
                  value={site}
                  onChange={(event) => setSite(event.target.value)}
                  className="w-full sm:w-56"
                >
                  <option value="all">Semua Site</option>
                  {siteOptions.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </Select>
                <Select
                  aria-label="Filter lini layanan"
                  value={division}
                  onChange={(event) =>
                    setDivision(event.target.value as "" | ServiceLine)
                  }
                  className="w-full sm:w-48"
                >
                  <option value="">Semua Lini Layanan</option>
                  <option value="security">Security</option>
                  <option value="cleaning">Cleaning</option>
                  <option value="manpower">Manpower</option>
                </Select>
              </div>
              <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                <span>
                  Menampilkan {visibleRows.length} dari {rows.length} aktivitas
                </span>
                {site !== "all" ? (
                  <button
                    type="button"
                    onClick={() => setSite("all")}
                    className="rounded-full bg-secondary px-2 py-0.5"
                  >
                    Site: {siteOptions.find((option) => option.value === site)?.label} ×
                  </button>
                ) : null}
                {division ? (
                  <button
                    type="button"
                    onClick={() => setDivision("")}
                    className="rounded-full bg-secondary px-2 py-0.5"
                  >
                    Lini layanan: {SERVICE_LABELS[division]} ×
                  </button>
                ) : null}
                {activeCategory !== "Semua" ? (
                  <button
                    type="button"
                    onClick={() => setCategory("Semua")}
                    className="rounded-full bg-secondary px-2 py-0.5"
                  >
                    Aktivitas: {activeCategory} ×
                  </button>
                ) : null}
              </div>
            </CardContent>
          </Card>

          <p className="text-sm text-muted-foreground">{ROLE_CONTEXT[activeRole].description}</p>

          <section
            aria-label="Ringkasan KPI Monitoring"
            className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4"
          >
            {kpis.map((kpi) => (
              <Card key={kpi.label} className="h-full rounded-md border-slate-200 shadow-sm">
                <CardContent className="flex items-start gap-3 p-4">
                  <span
                    className={cn(
                      "flex size-10 shrink-0 items-center justify-center rounded-full",
                      TONE_CLASS[kpi.tone].icon,
                    )}
                  >
                    <kpi.icon className="size-5" aria-hidden="true" />
                  </span>
                  <div className="min-w-0 space-y-0.5">
                    <p className="text-xs text-muted-foreground">{kpi.label}</p>
                    <p className="font-headline text-2xl font-bold tabular-nums">{kpi.value}</p>
                    <p className="text-xs text-muted-foreground">{kpi.sub}</p>
                  </div>
                </CardContent>
              </Card>
            ))}
          </section>

          <Card className="rounded-md border-slate-200 shadow-sm">
            <CardContent className="space-y-4 p-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h2 className="font-headline text-base font-semibold">
                  Aktivitas Operasional
                </h2>
                <div className="flex flex-wrap gap-1" role="group" aria-label="Filter kategori monitoring">
                  {categories.map((item) => (
                    <button
                      key={item}
                      type="button"
                      aria-pressed={activeCategory === item}
                      onClick={() => setCategory(item)}
                      className={cn(
                        "rounded-full px-3 py-1.5 text-xs font-medium transition-colors",
                        activeCategory === item
                          ? "bg-primary text-primary-foreground"
                          : "bg-muted text-foreground hover:bg-muted/70",
                      )}
                    >
                      {item}
                    </button>
                  ))}
                </div>
              </div>

              {visibleRows.length ? (
                <div className="w-full overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <caption className="sr-only">Aktivitas operasional real-time</caption>
                    <thead>
                      <tr className="border-b text-xs text-muted-foreground">
                        <th scope="col" className="pb-2 font-medium">Kegiatan</th>
                        <th scope="col" className="pb-2 font-medium">Site</th>
                        <th scope="col" className="pb-2 font-medium">Aktivitas</th>
                        <th scope="col" className="pb-2 font-medium">Lini layanan</th>
                        <th scope="col" className="pb-2 font-medium">Waktu</th>
                        <th scope="col" className="pb-2 font-medium">Status</th>
                        <th scope="col" className="pb-2 font-medium">Aksi</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y">
                      {visibleRows.map((row) => (
                        <tr key={row.id}>
                          <td className="py-3">
                            <p className="font-medium">{row.title}</p>
                            <p className="text-xs text-muted-foreground">{row.subtitle}</p>
                          </td>
                          <td className="py-3 text-xs">{row.site}</td>
                          <td className="py-3 text-xs">{row.category}</td>
                          <td className="py-3 text-xs">
                            {row.serviceLine ? SERVICE_LABELS[row.serviceLine] : "—"}
                          </td>
                          <td className="py-3 font-mono text-xs tabular-nums">{row.time}</td>
                          <td className="py-3">
                            <span className={cn("rounded-full px-2 py-0.5 text-xs", TONE_CLASS[row.tone].chip)}>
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
                  description="Tidak ada data yang cocok dengan filter site dan peran saat ini."
                />
              )}
            </CardContent>
          </Card>

          {metrics.length ? (
            <Card className="rounded-md border-slate-200 shadow-sm">
              <CardContent className="space-y-3 p-5">
                <h2 className="font-headline text-base font-semibold">Ringkasan Layanan</h2>
                {metrics.map((metric) => {
                  const scheduled = Math.max(metric.scheduled_count, 1);
                  const onDuty = Math.min(
                    100,
                    Math.round((metric.on_duty_count * 100) / scheduled),
                  );
                  return (
                    <div key={metric.service_line} className="flex items-center gap-4">
                      <span className="w-28 text-sm font-medium">
                        {SERVICE_LABELS[metric.service_line]}
                      </span>
                      <div className="h-2 flex-1 rounded-full bg-slate-100">
                        <div className="h-2 rounded-full bg-blue-600" style={{ width: `${onDuty}%` }} />
                      </div>
                      <span className="w-12 text-right font-mono text-xs tabular-nums">
                        {onDuty}%
                      </span>
                      <span className="w-40 text-right text-xs text-muted-foreground">
                        {metric.patrol_scan_count_today} patroli · {metric.cleaning_checklist_submission_count_today} checklist
                      </span>
                    </div>
                  );
                })}
              </CardContent>
            </Card>
          ) : null}
        </>
      ) : null}

      <Dialog open={selected !== null} onOpenChange={(open) => !open && setSelected(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{selected?.title ?? "Detail aktivitas"}</DialogTitle>
            <DialogDescription>{selected?.detail ?? ""}</DialogDescription>
          </DialogHeader>
          <dl className="grid grid-cols-2 gap-3 text-sm">
            <div>
              <dt className="text-xs text-muted-foreground">Site</dt>
              <dd className="font-medium">{selected?.site ?? "—"}</dd>
            </div>
            <div>
              <dt className="text-xs text-muted-foreground">Lini layanan</dt>
              <dd className="font-medium">
                {selected?.serviceLine ? SERVICE_LABELS[selected.serviceLine] : "—"}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-muted-foreground">PETUGAS</dt>
              <dd className="font-medium">{selected?.pic ?? "—"}</dd>
            </div>
            <div>
              <dt className="text-xs text-muted-foreground">Status</dt>
              <dd className="font-medium">{selected?.status ?? "—"}</dd>
            </div>
          </dl>
          {selected?.evidenceAvailable ? (
            <p className="text-xs text-emerald-700">Bukti foto tersedia di data absensi.</p>
          ) : null}
        </DialogContent>
      </Dialog>
    </div>
  );
}
