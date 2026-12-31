"use client";

import {
  AlertTriangle,
  ArrowRight,
  CarFront,
  CalendarClock,
  RefreshCcw,
  Route,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Users,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { useMemo, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/feedback";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useSession } from "@/hooks/use-session";
import type {
  DashboardClientServiceOverview,
  DashboardCommandCenter,
  DashboardData,
  PermissionKey,
} from "@/lib/api/types";
import { hasPermission } from "@/lib/auth/permissions";
import { operationalLabel } from "@/lib/operational-copy";
import { formatDateTime, formatNumber, titleize } from "@/lib/utils";

type ServiceLine = DashboardClientServiceOverview["service_line"];
type ServiceFilter = "all" | ServiceLine;
type Tone = "success" | "warning" | "danger" | "secondary";

interface ActivityItem {
  id: string;
  category: string;
  title: string;
  detail: string;
  occurredAt?: string | null;
  status: string;
  tone: Tone;
  isBko?: boolean;
}

const SERVICE_META: Record<ServiceLine, { label: string; icon: LucideIcon; border: string }> = {
  driver: { label: "Driver", icon: CarFront, border: "border-l-teal-600" },
  security: { label: "Keamanan", icon: ShieldCheck, border: "border-l-blue-600" },
  cleaning: { label: "Kebersihan", icon: Sparkles, border: "border-l-emerald-600" },
  manpower: { label: "Penyediaan tenaga kerja", icon: Users, border: "border-l-orange-600" },
};

const ROSTER_STATUS: Record<string, { label: string; tone: Tone }> = {
  assigned: { label: operationalLabel("assigned"), tone: "warning" },
  checked_in: { label: operationalLabel("checked_in"), tone: "success" },
  checked_out: { label: operationalLabel("checked_out"), tone: "secondary" },
  completed: { label: operationalLabel("completed"), tone: "success" },
  missed: { label: operationalLabel("missed"), tone: "danger" },
  replaced: { label: operationalLabel("replaced"), tone: "secondary" },
  cancelled: { label: operationalLabel("cancelled"), tone: "secondary" },
};

function buildActivityFeed(commandCenter?: DashboardCommandCenter | null): ActivityItem[] {
  if (!commandCenter) return [];

  const roster: ActivityItem[] = commandCenter.roster_today.map((item) => {
    const status = ROSTER_STATUS[item.status] ?? { label: titleize(item.status), tone: "secondary" as const };
    return {
      id: `roster-${item.id}`,
      category: "Penugasan",
      title: item.post_name,
      detail: [item.employee_name ?? "Belum ditugaskan", item.employee_number]
        .filter(Boolean)
        .join(" · "),
      occurredAt: item.planned_start ?? item.duty_date,
      status: status.label,
      tone: status.tone,
      isBko: item.is_bko,
    };
  });

  const patrols: ActivityItem[] = commandCenter.recent_patrols.map((item) => {
    const tone: Tone = item.finding_status === "incident"
      ? "danger"
      : item.finding_status === "anomaly"
        ? "warning"
        : "success";
    return {
      id: `patrol-${item.id}`,
      category: "Patroli",
      title: item.checkpoint_name ?? "Titik patroli",
      detail: [item.employee_name, item.note].filter(Boolean).join(" · ") || "Tidak ada catatan tambahan",
      occurredAt: item.scanned_at,
      status: item.finding_status === "normal" ? "Normal" : operationalLabel(item.finding_status),
      tone,
    };
  });

  const sosEvents: ActivityItem[] = commandCenter.recent_sos.map((item) => ({
    id: `sos-${item.id}`,
    category: "SOS",
    title: `SOS · ${titleize(item.severity)}`,
    detail: [item.employee_name, item.office_name, item.note].filter(Boolean).join(" · ") || "Detail tidak tersedia",
    occurredAt: item.triggered_at,
    status: item.status === "open" ? "Terbuka" : operationalLabel(item.status),
    tone: item.status === "open" ? "danger" : "secondary",
  }));

  const notifications: ActivityItem[] = commandCenter.notifications.map((item) => ({
    id: `notification-${item.id}`,
    category: "Notifikasi",
    title: item.title,
    detail: item.body,
    occurredAt: item.created_at,
    status: item.acknowledged_at ? "Ditinjau" : "Belum ditinjau",
    tone: item.acknowledged_at ? "secondary" : "warning",
  }));

  return [...roster, ...patrols, ...sosEvents, ...notifications]
    .sort((left, right) => Date.parse(right.occurredAt ?? "") - Date.parse(left.occurredAt ?? ""))
    .slice(0, 5);
}

function MetricCard({
  label,
  value,
  detail,
  badge,
  icon: Icon,
  tone,
}: {
  label: string;
  value: string;
  detail: string;
  badge: string;
  icon: LucideIcon;
  tone: "blue" | "green" | "amber" | "red";
}) {
  const iconTone = {
    blue: "bg-blue-50 text-blue-700",
    green: "bg-emerald-50 text-emerald-700",
    amber: "bg-amber-50 text-amber-700",
    red: "bg-red-50 text-red-700",
  }[tone];

  return (
    <Card className="flex min-h-36 flex-col justify-between rounded-xl border-slate-200 p-4 shadow-sm">
      <div className="flex items-start justify-between gap-3">
        <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">{label}</p>
        <span className={`flex size-8 shrink-0 items-center justify-center rounded-lg ${iconTone}`}>
          <Icon className="size-4" aria-hidden="true" />
        </span>
      </div>
      <div>
        <div className="flex items-center gap-2">
          <p className="font-headline text-2xl font-bold tracking-tight tabular-nums text-foreground">{value}</p>
          <Badge variant={tone === "red" ? "danger" : tone === "amber" ? "warning" : tone === "green" ? "success" : "info"}>{badge}</Badge>
        </div>
        <p className="mt-1 text-xs text-muted-foreground">{detail}</p>
      </div>
    </Card>
  );
}

const QUICK_ACTIONS: Array<{ label: string; href: string; permission: PermissionKey; icon: LucideIcon }> = [
  { label: "Buka laporan operasional", href: "/reports", permission: "reports.read", icon: CalendarClock },
  { label: "Tinjau log audit", href: "/audit", permission: "audit.read", icon: ShieldAlert },
];

export function SuperAdminOverview({ data }: { data: DashboardData }) {
  const { session } = useSession();
  const [serviceFilter, setServiceFilter] = useState<ServiceFilter>("all");
  const attendance = data.attendance;
  const commandCenter = data.command_center;
  const metrics = new Map((commandCenter?.metrics ?? []).map((metric) => [metric.key, metric.value]));
  const security = data.client_service_overview.find((service) => service.service_line === "security");
  const activeDuty = (attendance.present ?? 0) + (attendance.late ?? 0);
  const expected = attendance.expected ?? 0;
  const pendingSync = attendance.pending_offline_sync ?? 0;
  const handoversPending = metrics.get("handover_pending") ?? 0;
  const openSos = metrics.get("open_sos") ?? 0;
  const feed = useMemo(() => buildActivityFeed(commandCenter), [commandCenter]);
  const services = data.client_service_overview.filter(
    (service) => serviceFilter === "all" || service.service_line === serviceFilter,
  );
  const quickActions = QUICK_ACTIONS.filter(({ permission }) =>
    hasPermission(session?.permissions, permission),
  );

  return (
    <div className="space-y-5">
      <section aria-label="Ringkasan KPI operasional" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard
          label="Personel hadir"
          value={`${formatNumber(activeDuty)} / ${formatNumber(expected)}`}
          detail={expected ? `${attendance.attendance_rate ?? 0}% tingkat kehadiran · ${formatNumber(attendance.active_employees ?? 0)} personel aktif` : "Tidak ada jadwal kerja pada periode ini"}
          badge={expected ? "Kehadiran" : "Tanpa jadwal"}
          icon={Users}
          tone="green"
        />
        <MetricCard
          label="Progres patroli"
          value={formatNumber(security?.patrol_scans ?? 0)}
          detail={`${formatNumber(security?.patrol_incidents ?? 0)} temuan patroli pada periode terpilih`}
          badge="Scan patroli"
          icon={Route}
          tone="blue"
        />
        <MetricCard
          label="Insiden dan eskalasi SOS"
          value={formatNumber(openSos)}
          detail={`${formatNumber(security?.patrol_incidents ?? 0)} temuan patroli · SOS terbuka dalam cakupan`}
          badge={openSos > 0 ? "Perlu perhatian" : "Terpantau"}
          icon={ShieldAlert}
          tone={openSos > 0 ? "red" : "blue"}
        />
        <MetricCard
          label="Sinkronisasi dan tindak lanjut"
          value={formatNumber(pendingSync)}
          detail={`${formatNumber(handoversPending)} serah terima tertunda · ${formatNumber(attendance.pending_approvals ?? 0)} persetujuan`}
          badge={pendingSync > 0 || handoversPending > 0 ? "Perlu ditinjau" : "Terkini"}
          icon={RefreshCcw}
          tone={pendingSync > 0 || handoversPending > 0 ? "amber" : "green"}
        />
      </section>

      <section className="grid items-start gap-5 xl:grid-cols-12">
        <Card className="overflow-hidden rounded-xl border-slate-200 shadow-sm xl:col-span-8">
          <CardHeader className="flex flex-row items-center justify-between gap-3 border-b border-slate-200 px-5 py-4">
            <div>
              <CardTitle className="font-headline text-base">Pemantauan shift, patroli, dan notifikasi</CardTitle>
              <CardDescription className="mt-1">Aktivitas terbaru dalam tenant dan periode yang dipilih.</CardDescription>
            </div>
            <Badge variant="outline">{formatNumber(feed.length)} aktivitas</Badge>
          </CardHeader>
          <CardContent className="p-0">
            {feed.length ? (
              <div className="overflow-x-auto">
                <Table>
                  <TableHeader>
                    <TableRow className="bg-slate-50 hover:bg-slate-50">
                      <TableHead className="min-w-52">Operasional dan lokasi</TableHead>
                      <TableHead className="min-w-56">Personel dan detail</TableHead>
                      <TableHead className="min-w-32">Waktu</TableHead>
                      <TableHead>Status</TableHead>
                      <TableHead className="text-right">Aksi</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {feed.map((item) => (
                      <TableRow key={item.id}>
                        <TableCell>
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-medium text-foreground">{item.title}</span>
                            {item.isBko ? <Badge variant="warning">BKO</Badge> : null}
                          </div>
                          <p className="mt-1 text-xs text-muted-foreground">{item.category}</p>
                        </TableCell>
                        <TableCell className="max-w-72 whitespace-normal text-sm text-muted-foreground">{item.detail}</TableCell>
                        <TableCell className="text-xs text-muted-foreground">{formatDateTime(item.occurredAt)}</TableCell>
                        <TableCell><Badge variant={item.tone}>{item.status}</Badge></TableCell>
                        <TableCell className="text-right">
                          <Button asChild size="sm" variant="ghost" className="gap-1">
                            <Link href="#command-center">Detail <ArrowRight className="size-3.5" /></Link>
                          </Button>
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            ) : (
              <div className="p-5">
                <EmptyState title="Belum ada aktivitas operasional" description="Roster, patroli, SOS, dan notifikasi akan muncul saat tersedia pada cakupan ini." />
              </div>
            )}
          </CardContent>
        </Card>

        <div className="flex flex-col gap-5 xl:col-span-4">
          <Card role="region" aria-label="Portofolio layanan" className="rounded-xl border-slate-200 shadow-sm">
            <CardHeader className="pb-3">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <CardTitle className="font-headline text-base">Layanan dan modul</CardTitle>
                  <CardDescription className="mt-1">Ringkasan kontrak aktif dan operasional per layanan.</CardDescription>
                </div>
                <label className="sr-only" htmlFor="service-portfolio-filter">Filter layanan</label>
                <select
                  id="service-portfolio-filter"
                  aria-label="Filter layanan pada portofolio"
                  className="h-9 rounded-md border border-input bg-background px-3 text-sm"
                  value={serviceFilter}
                  onChange={(event) => setServiceFilter(event.target.value as ServiceFilter)}
                >
                  <option value="all">Semua layanan</option>
                  <option value="security">Keamanan</option>
                  <option value="cleaning">Kebersihan</option>
                  <option value="manpower">Manpower</option>
                  <option value="driver">Driver</option>
                </select>
              </div>
              <p className="text-xs text-muted-foreground">Filter ini hanya memengaruhi kartu layanan; KPI mengikuti organisasi, lokasi, dan periode.</p>
            </CardHeader>
            <CardContent className="space-y-3">
              {services.length ? services.map((service) => {
                const meta = SERVICE_META[service.service_line];
                const Icon = meta.icon;
                const serviceMetric = service.service_line === "security"
                  ? { label: "Scan patroli", value: service.patrol_scans }
                  : service.service_line === "cleaning"
                    ? { label: "Aktivitas kebersihan", value: service.cleaning_activities }
                    : { label: "Penugasan roster", value: service.roster_assignments };
                return (
                  <div key={service.service_line} className={`rounded-lg border border-l-4 border-slate-200 bg-slate-50/60 p-3 ${meta.border}`}>
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2 font-semibold text-foreground">
                        <Icon className="size-4 text-muted-foreground" aria-hidden="true" />
                        {meta.label}
                      </div>
                      <Badge variant="secondary">{formatNumber(service.active_contracts)} kontrak</Badge>
                    </div>
                    <div className="mt-3 grid grid-cols-3 gap-2 text-sm">
                      <div><p className="font-semibold tabular-nums">{formatNumber(service.active_clients)}</p><p className="text-xs text-muted-foreground">Klien</p></div>
                      <div><p className="font-semibold tabular-nums">{formatNumber(service.active_offices)}</p><p className="text-xs text-muted-foreground">Lokasi</p></div>
                      <div><p className="font-semibold tabular-nums">{formatNumber(service.roster_assignments)}</p><p className="text-xs text-muted-foreground">Penugasan</p></div>
                    </div>
                    <div className="mt-3 flex items-center justify-between border-t border-slate-200 pt-2 text-xs">
                      <span className="text-muted-foreground">{serviceMetric.label}</span>
                      <span className="font-semibold tabular-nums text-foreground">{formatNumber(serviceMetric.value)}</span>
                    </div>
                    {service.service_line === "cleaning" && service.open_cleaning_issues > 0 ? (
                      <p className="mt-2 flex items-center gap-1 text-xs font-medium text-amber-700">
                        <AlertTriangle className="size-3.5" /> {formatNumber(service.open_cleaning_issues)} isu terbuka
                      </p>
                    ) : null}
                  </div>
                );
              }) : (
                <EmptyState title="Belum ada layanan berkontrak aktif" description="Layanan akan muncul saat kontrak aktif tersedia pada cakupan terpilih." />
              )}
            </CardContent>
          </Card>

          <Card className="rounded-xl border-slate-200 shadow-sm">
            <CardHeader className="pb-3">
              <CardTitle className="font-headline text-base">Aksi cepat super admin</CardTitle>
              <CardDescription>Kelola tenant, pantau operasional, dan tinjau tata kelola.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-2">
              {quickActions.length ? quickActions.map((action) => {
                const Icon = action.icon;
                return (
                  <Button key={action.href} asChild variant="outline" className="w-full justify-between">
                    <Link href={action.href}>
                      <span className="flex items-center gap-2"><Icon className="size-4 text-primary" />{action.label}</span>
                      <ArrowRight className="size-4 text-muted-foreground" />
                    </Link>
                  </Button>
                );
              }) : (
                <EmptyState title="Tidak ada aksi tersedia" description="Aksi ditampilkan sesuai izin akun." />
              )}
            </CardContent>
          </Card>
        </div>
      </section>
    </div>
  );
}
