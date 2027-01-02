"use client";

import {
  AlertTriangle,
  Building2,
  CheckCircle2,
  ClipboardCheck,
  RefreshCw,
  ShieldCheck,
  Siren,
  Users,
} from "lucide-react";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { type ReactNode, useCallback, useEffect, useMemo, useState } from "react";

import { AggregatePortal } from "./aggregate";
import { Settlement } from "./settlement";
import { PageHeader } from "@/components/shared/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { EmptyState } from "@/components/ui/feedback";
import { Select } from "@/components/ui/select";
import { useSession } from "@/hooks/use-session";
import { api } from "@/lib/api/client";
import { clockIn, dateLabel, DEFAULT_TIMEZONE, zoneLabel } from "@/lib/timezone";
import { cn } from "@/lib/utils";

type ServiceLine = "security" | "cleaning" | "manpower";
type ServiceFilter = "all" | ServiceLine;
type FocusFilter = "all" | "cleaning" | "security" | "kehadiran";

interface PortalOverview {
  summary: {
    generated_at: string;
    site_count: number;
    on_duty_count: number;
    expected_count: number;
    late_count: number;
    incident_count: number;
  };
  services: { code: ServiceLine; label: string }[];
  service_metrics: {
    service_line: ServiceLine;
    scheduled_count: number;
    on_duty_count: number;
    late_count: number;
    bko_replacement_count: number;
    patrol_scan_count_today: number;
    security_incident_count_today: number;
    cleaning_area_assignment_count_today: number;
    cleaning_checklist_submission_count_today: number;
    cleaning_open_issue_count: number;
    cleaning_inspection_count_today: number;
  }[];
  sites: { office_id: string; office_name: string; service_lines: ServiceLine[] }[];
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
    status: "normal" | "temuan" | "insiden";
    detail: string;
    resolution: string | null;
  }[];
  billing_reports: {
    id: string;
    period_start: string;
    period_end: string;
    rows: {
      office_id: string;
      office_name: string;
      service_line: ServiceLine;
      scheduled: number;
      present: number;
      bko: number;
      alpha: number;
      sick: number;
      izin: number;
      regular_hours: number;
      overtime_hours: number;
      sla_pct: number;
    }[];
  }[];
  organization: { id: string; name: string } | null;
}

const serviceStyles: Record<ServiceLine, string> = {
  security: "border-blue-200 bg-blue-50 text-blue-800",
  cleaning: "border-emerald-200 bg-emerald-50 text-emerald-800",
  manpower: "border-violet-200 bg-violet-50 text-violet-800",
};

const toneStyles = {
  success: "bg-[#DCFCE7] text-[#166534]",
  warning: "bg-[#FEF3C7] text-[#92400E]",
  danger: "bg-[#FFDAD6] text-[#93000A]",
  info: "bg-[#E7EAFF] text-[#155EEF]",
  neutral: "bg-slate-100 text-slate-600",
} as const;

const portalClock = clockIn(DEFAULT_TIMEZONE);
const portalZone = zoneLabel(DEFAULT_TIMEZONE);

function formatTime(value: string | null) {
  if (!value) return "—";
  return portalClock.format(new Date(value));
}

function formatDate(value: string) {
  return dateLabel(value, { day: "2-digit", month: "short", year: "numeric" });
}

function ServiceBadge({ service, label }: { service: ServiceLine; label: string }) {
  return <Badge variant="outline" className={cn("font-medium", serviceStyles[service])}>{label}</Badge>;
}

function KpiCard({
  label,
  value,
  hint,
  icon: Icon,
  tone,
}: {
  label: string;
  value: string;
  hint: string;
  icon: typeof ShieldCheck;
  tone: keyof typeof toneStyles;
}) {
  return (
    <Card className="h-full border-slate-200 p-4 shadow-sm">
      <div className="flex items-start gap-3">
        <span className={cn("flex size-10 shrink-0 items-center justify-center rounded-full", toneStyles[tone])}>
          <Icon className="size-5" aria-hidden="true" />
        </span>
        <div className="min-w-0">
          <p className="text-xs text-slate-500">{label}</p>
          <p className="text-[1.75rem] font-semibold leading-tight tabular-nums text-slate-900">{value}</p>
          <p className="text-xs text-slate-500">{hint}</p>
        </div>
      </div>
    </Card>
  );
}

type MonitorRow = {
  id: string;
  area: string;
  site: string;
  service: ServiceLine;
  person: string;
  time: string;
  status: string;
  tone: keyof typeof toneStyles;
  kind: "kehadiran" | "cleaning" | "security";
  evidence: boolean;
  detail?: string;
  resolution?: string | null;
};

type ProofTarget = { title: string; meta: string[]; evidence: boolean };

export default function ClientPortalPage() {
  const { can, session } = useSession();
  if (can("driver.portal_only")) redirect("/driver/portal");
  if (!session || !can("client_portal.read") || session.permissions.release_features?.client_portal !== true) notFound();
  const { user_id, organization_id, release_features } = session.permissions;
  if (session.permissions.roles.includes("client_viewer")) {
    const scope = JSON.stringify([user_id, organization_id, session.permissions.office_ids, release_features]);
    return <><Settlement scope={scope} /><AggregatePortal key={scope} scope={scope} driver={can("driver.reports")} /></>;
  }
  return <ActivePortal key={JSON.stringify([user_id, organization_id, release_features])} />;
}

function ActivePortal() {
  const { can, session } = useSession();
  const showRoster = session?.permissions.release_features?.roster === true && !session.permissions.roles.includes("client_viewer");
  const showBilling = session?.permissions.release_features?.billing === true;
  const [service, setService] = useState<ServiceFilter>("all");
  const [focus, setFocus] = useState<FocusFilter>("all");
  const [site, setSite] = useState("all");
  const [overview, setOverview] = useState<PortalOverview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [proof, setProof] = useState<ProofTarget | null>(null);

  const loadOverview = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.get<PortalOverview>("/client-portal/overview", {
        params: site === "all" ? undefined : { office_id: site },
      });
      setOverview(data);
    } catch (e: unknown) {
      setOverview(null);
      setError(e instanceof Error ? e.message : "Gagal memuat portal pelanggan");
    } finally {
      setLoading(false);
    }
  }, [site]);

  useEffect(() => {
    let active = true;
    const fetchOverview = async () => {
      try {
        const data = await api.get<PortalOverview>("/client-portal/overview", {
          params: site === "all" ? undefined : { office_id: site },
        });
        if (active) {
          setOverview(data);
          setError(null);
        }
      } catch (e: unknown) {
        if (active) {
          setOverview(null);
          setError(e instanceof Error ? e.message : "Gagal memuat portal pelanggan");
        }
      } finally {
        if (active) setLoading(false);
      }
    };
    void fetchOverview();
    return () => { active = false; };
  }, [site]);

  const serviceLabel = useMemo(
    () => new Map((overview?.services ?? []).map((item) => [item.code, item.label])),
    [overview?.services],
  );
  const visiblePersonnel = useMemo(
    () => (overview?.on_duty ?? []).filter((row) => service === "all" || row.service_line === service),
    [overview?.on_duty, service],
  );
  const visibleRoster = useMemo(
    () => (overview?.roster ?? []).filter((row) => service === "all" || row.service_line === service),
    [overview?.roster, service],
  );
  const visiblePatrols = useMemo(
    () => (service === "all" || service === "security" ? overview?.patrol_logs ?? [] : []),
    [overview?.patrol_logs, service],
  );
  const visibleBilling = useMemo(
    () => (showBilling ? overview?.billing_reports ?? [] : [])
      .map((report) => ({
        ...report,
        rows: report.rows.filter((row) => service === "all" || row.service_line === service),
      }))
      .filter((report) => report.rows.length > 0),
    [overview?.billing_reports, service, showBilling],
  );
  const visibleServiceMetrics = useMemo(
    () => (overview?.service_metrics ?? []).filter(
      (item) => service === "all" || item.service_line === service,
    ),
    [overview?.service_metrics, service],
  );

  const stats = useMemo(() => {
    const slaRows = visibleBilling.flatMap((report) => report.rows);
    const sla = slaRows.length
      ? Math.round((slaRows.reduce((sum, row) => sum + row.sla_pct, 0) / slaRows.length) * 10) / 10
      : null;
    const cleaning = visibleServiceMetrics.filter((item) => item.service_line === "cleaning");
    const security = visibleServiceMetrics.filter((item) => item.service_line === "security");
    const cleaningAssigned = cleaning.reduce((sum, item) => sum + item.cleaning_area_assignment_count_today, 0);
    const cleaningDone = cleaning.reduce((sum, item) => sum + item.cleaning_checklist_submission_count_today, 0);
    const patrolScans = security.reduce((sum, item) => sum + item.patrol_scan_count_today, 0);
    const openIssues =
      (overview?.summary.incident_count ?? 0) +
      cleaning.reduce((sum, item) => sum + item.cleaning_open_issue_count, 0);
    const onDuty = overview?.summary.on_duty_count ?? 0;
    const expected = overview?.summary.expected_count ?? 0;
    const onTimePct = expected > 0
      ? Math.round(((expected - (overview?.summary.late_count ?? 0)) / expected) * 100)
      : null;
    return { sla, cleaningAssigned, cleaningDone, patrolScans, openIssues, onDuty, expected, onTimePct };
  }, [overview, visibleBilling, visibleServiceMetrics]);

  const monitorRows = useMemo<MonitorRow[]>(() => {
    const attendance: MonitorRow[] = visiblePersonnel.map((person) => ({
      id: `att-${person.employee_id}`,
      area: person.post_name ?? "Penempatan belum tersedia",
      site: person.office_name,
      service: person.service_line ?? "manpower",
      person: person.employee_name,
      time: formatTime(person.check_in_at),
      status: person.status,
      tone: person.late ? "warning" : "success",
      kind: "kehadiran",
      evidence: person.evidence_available,
      detail: person.late ? "Check-in terlambat" : "Check-in tercatat",
    }));
    const patrols: MonitorRow[] = visiblePatrols.map((log) => ({
      id: `pat-${log.id}`,
      area: log.location ?? log.office_name,
      site: log.office_name,
      service: "security",
      person: "Tim patroli",
      time: formatTime(log.time),
      status: log.status,
      tone: log.status === "insiden" ? "danger" : log.status === "temuan" ? "warning" : "success",
      kind: "security",
      evidence: false,
      detail: log.detail,
      resolution: log.resolution,
    }));
    return [...attendance, ...patrols].filter((row) => {
      if (focus === "all") return true;
      if (focus === "kehadiran") return row.kind === "kehadiran";
      return row.service === focus;
    });
  }, [visiblePersonnel, visiblePatrols, focus]);

  const findings = useMemo(
    () => visiblePatrols.filter((item) => item.status !== "normal"),
    [visiblePatrols],
  );

  if (loading && !overview) {
    return <div className="p-8 text-sm text-muted-foreground">Memuat data monitoring...</div>;
  }

  if (!overview) {
    return (
      <div className="space-y-4">
        <PageHeader title="Monitoring Operasional" description="Pantau layanan sesuai kontrak aktif Anda." />
        <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-900">
          <div className="flex items-start gap-2">
            <AlertTriangle className="mt-0.5 size-4 shrink-0" />
            <p>{error ?? "Data monitoring belum tersedia."}</p>
          </div>
          <Button className="mt-3" size="sm" variant="outline" onClick={() => void loadOverview()}>
            <RefreshCw className="size-4" /> Coba lagi
          </Button>
        </div>
      </div>
    );
  }

  const summary = overview.summary;
  const generatedAt = portalClock.format(new Date(summary.generated_at));
  const cleaningPct = stats.cleaningAssigned > 0
    ? Math.min(100, Math.round((stats.cleaningDone / stats.cleaningAssigned) * 100))
    : 0;
  const onTimePct = stats.onTimePct ?? 0;

  function openProof(row: MonitorRow) {
    setProof({
      title: row.area,
      meta: [
        `Lokasi: ${row.site}`,
        `Petugas: ${row.person}`,
        `Waktu: ${row.time} ${portalZone}`,
        `Status: ${row.status}`,
        ...(row.detail ? [row.detail] : []),
        ...(row.resolution ? [`Tindak lanjut: ${row.resolution}`] : []),
        row.evidence
          ? "Bukti tersedia di sistem WSAMS."
          : "Bukti gambar tidak disediakan di portal klien.",
      ],
      evidence: row.evidence,
    });
  }

  const detailSections: ReactNode[] = [
    <section key="personnel" className="space-y-3">
      <h2 className="text-lg font-semibold">Personel Bertugas</h2>
      <div className="overflow-x-auto rounded-lg border bg-white">
        <table className="w-full text-left text-sm">
          <thead className="border-b bg-slate-50 text-xs text-muted-foreground">
            <tr>
              <th className="px-4 py-3 font-medium">Personel</th>
              <th className="px-4 py-3 font-medium">Layanan</th>
              <th className="px-4 py-3 font-medium">Lokasi / Pos</th>
              <th className="px-4 py-3 font-medium">Check-in</th>
              <th className="px-4 py-3 font-medium">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {visiblePersonnel.map((person) => (
              <tr key={person.employee_id}>
                <td className="px-4 py-3">
                  <div className="font-medium">{person.employee_name}</div>
                  <div className="font-mono text-xs text-muted-foreground">{person.employee_code ?? "—"}</div>
                </td>
                <td className="px-4 py-3">
                  {person.service_line ? (
                    <ServiceBadge service={person.service_line} label={serviceLabel.get(person.service_line) ?? person.service_line} />
                  ) : "—"}
                </td>
                <td className="px-4 py-3">
                  <div>{person.post_name ?? "Penempatan belum tersedia"}</div>
                  <div className="text-xs text-muted-foreground">{person.office_name}</div>
                </td>
                <td className="px-4 py-3 font-mono">{formatTime(person.check_in_at)}</td>
                <td className="px-4 py-3"><Badge variant="outline">{person.status}</Badge></td>
              </tr>
            ))}
            {!visiblePersonnel.length ? (
              <tr><td colSpan={5} className="px-4 py-10 text-center text-muted-foreground">Tidak ada personel bertugas untuk filter ini.</td></tr>
            ) : null}
          </tbody>
        </table>
      </div>
    </section>,
    showRoster && <section key="roster" className="space-y-3">
      <h2 className="text-lg font-semibold">Penempatan Hari Ini</h2>
      <div className="grid gap-3 md:grid-cols-2">
        {visibleRoster.map((item) => (
          <Card key={item.id} className="shadow-none">
            <CardContent className="flex flex-wrap items-start justify-between gap-3 p-4">
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-sm font-medium">{item.post_name}</span>
                  <ServiceBadge service={item.service_line} label={serviceLabel.get(item.service_line) ?? item.service_line} />
                </div>
                <p className="text-sm">{item.employee_name} <span className="font-mono text-xs text-muted-foreground">{item.employee_code ?? ""}</span></p>
                <p className="text-xs text-muted-foreground">{item.office_name}</p>
              </div>
              <div className="text-right text-xs text-muted-foreground">
                <div>{formatTime(item.planned_start)}–{formatTime(item.planned_end)} {portalZone}</div>
                <div className="mt-1 capitalize">{item.status.replaceAll("_", " ")}</div>
              </div>
            </CardContent>
          </Card>
        ))}
        {!visibleRoster.length ? (
          <p className="rounded-lg border border-dashed p-6 text-center text-sm text-muted-foreground md:col-span-2">Tidak ada penempatan terjadwal untuk filter ini.</p>
        ) : null}
      </div>
    </section>,
    showBilling && <section key="billing" className="space-y-3">
      <h2 className="text-lg font-semibold">Laporan Layanan</h2>
      <p className="text-sm text-muted-foreground">Hanya laporan disetujui yang ditampilkan, dibatasi pada lokasi & layanan kontrak.</p>
      {visibleBilling.map((report) => (
        <Card key={report.id} className="shadow-none">
          <CardHeader className="pb-3">
            <CardTitle className="text-sm">Periode {formatDate(report.period_start)} – {formatDate(report.period_end)}</CardTitle>
          </CardHeader>
          <CardContent className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b text-xs text-muted-foreground">
                <tr>
                  <th className="pb-2 font-medium">Lokasi</th>
                  <th className="pb-2 font-medium">Layanan</th>
                  <th className="pb-2 font-medium">Hadir / Jadwal</th>
                  <th className="pb-2 font-medium">Jam kerja</th>
                  <th className="pb-2 font-medium">SLA</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {report.rows.map((row) => (
                  <tr key={`${row.office_id}-${row.service_line}`}>
                    <td className="py-2">{row.office_name}</td>
                    <td className="py-2"><ServiceBadge service={row.service_line} label={serviceLabel.get(row.service_line) ?? row.service_line} /></td>
                    <td className="py-2 tabular-nums">{row.present} / {row.scheduled}</td>
                    <td className="py-2 tabular-nums">{row.regular_hours.toFixed(1)} jam</td>
                    <td className="py-2 tabular-nums">{row.sla_pct.toFixed(1)}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      ))}
      {!visibleBilling.length ? (
        <div className="flex items-center gap-2 rounded-lg border border-dashed p-5 text-sm text-muted-foreground">
          <CheckCircle2 className="size-4" /> Belum ada laporan disetujui untuk filter ini.
        </div>
      ) : null}
    </section>,
  ];

  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        title="Monitoring Operasional"
        description={`${overview.organization?.name ?? "Perusahaan"} · Data dibatasi pada layanan dan lokasi dalam kontrak aktif.`}
        actions={
          <div className="flex items-center gap-2">
            {can("driver.reports") && <Link className="text-sm font-medium text-teal-800 underline" href="/driver/reports">Laporan Driver</Link>}
            <span className="inline-flex items-center gap-1.5 rounded-full bg-[#DCFCE7] px-2.5 py-1 font-mono text-xs tabular-nums text-[#166534]">
              <span aria-hidden="true" className="size-2 rounded-full bg-[#15803D]" />
              Diperbarui {generatedAt} {portalZone}
            </span>
            <Button size="sm" variant="outline" disabled={loading} onClick={() => void loadOverview()}>
              <RefreshCw className={cn("size-4", loading && "animate-spin")} /> Perbarui
            </Button>
          </div>
        }
      />

      {error ? (
        <div role="alert" className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          Data terakhir tetap ditampilkan. Pembaruan gagal: {error}
        </div>
      ) : null}

      <section aria-label="Pengaturan tampilan monitoring" className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <div className="flex flex-wrap items-center gap-3">
          <Badge variant="info">Client Pengguna Jasa</Badge>
          {overview.services.length > 1 ? (
            <div className="flex flex-wrap gap-2" role="group" aria-label="Filter layanan">
              <button type="button" onClick={() => setService("all")} className={cn("rounded-full px-3 py-1.5 text-xs font-medium", service === "all" ? "bg-[#155EEF] text-white" : "border bg-white text-slate-600")}>Semua Layanan</button>
              {overview.services.map((item) => (
                <button key={item.code} type="button" onClick={() => setService(item.code)} className={cn("rounded-full px-3 py-1.5 text-xs font-medium", service === item.code ? "bg-[#155EEF] text-white" : "border bg-white text-slate-600")}>{item.label}</button>
              ))}
              {session?.permissions.roles.includes("client_viewer") && can("driver.reports") &&
                <Link href="/driver/portal" className="rounded-full border bg-white px-3 py-1.5 text-xs font-medium">Driver</Link>}
            </div>
          ) : (
            <p className="text-sm text-muted-foreground">Layanan kontrak: {overview.services[0]?.label ?? "Belum ada layanan aktif"}</p>
          )}
        </div>
        <Select value={site} onChange={(event) => { setLoading(true); setSite(event.target.value); setService("all"); }} className="w-[240px]" aria-label="Pilih site monitoring">
          <option value="all">Semua Lokasi ({overview.sites.length})</option>
          {overview.sites.map((item) => (
            <option key={item.office_id} value={item.office_id}>Site: {item.office_name}</option>
          ))}
        </Select>
      </section>

      <section aria-label="Ringkasan KPI monitoring" className="grid grid-cols-1 gap-5 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard label="Kepatuhan SLA" value={stats.sla === null ? "—" : `${stats.sla}%`} hint={stats.sla === null ? "Belum ada laporan disetujui" : "Rata-rata laporan disetujui"} icon={ShieldCheck} tone="success" />
        <KpiCard label="Personel Bertugas" value={`${stats.onDuty} / ${stats.expected}`} hint="Sesuai kontrak aktif" icon={Users} tone="info" />
        <KpiCard
          label="Progres Layanan Hari Ini"
          value={stats.cleaningAssigned > 0 ? `${stats.cleaningDone}/${stats.cleaningAssigned}` : `${stats.patrolScans}`}
          hint={stats.cleaningAssigned > 0 ? "Checklist cleaning selesai" : "Patroli tercatat hari ini"}
          icon={ClipboardCheck}
          tone="info"
        />
        <KpiCard label="Temuan Terbuka" value={`${stats.openIssues}`} hint="Insiden & isu cleaning aktif" icon={Siren} tone="warning" />
      </section>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <section aria-label="Pemantauan area dan checkpoint" className="lg:col-span-8">
          <Card className="h-full border-slate-200 p-5 shadow-sm">
            <header className="mb-4 flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-base font-semibold text-slate-900">Pemantauan Area & Checkpoint</h2>
                <p className="text-xs text-slate-500">Personel bertugas dan log patroli sesuai kontrak aktif.</p>
              </div>
              <div className="flex flex-wrap gap-2" role="group" aria-label="Filter fokus monitoring">
                {(["all", "cleaning", "security", "kehadiran"] as FocusFilter[]).map((item) => (
                  <button key={item} type="button" onClick={() => setFocus(item)} aria-pressed={focus === item} className={cn("rounded-full px-3 py-1.5 text-xs font-medium", focus === item ? "bg-[#155EEF] text-white" : "bg-slate-100 text-slate-600 hover:bg-slate-200")}>
                    {item === "all" ? "Semua" : item === "cleaning" ? "Cleaning" : item === "security" ? "Security" : "Kehadiran"}
                  </button>
                ))}
              </div>
            </header>
            {monitorRows.length ? (
              <div className="overflow-x-auto">
                <table className="w-full border-collapse text-left text-sm">
                  <caption className="sr-only">Pemantauan area dan checkpoint — data kontrak aktif</caption>
                  <thead>
                    <tr className="border-b border-slate-200 bg-slate-50 text-xs text-slate-500">
                      <th scope="col" className="px-3 py-3 font-medium">Area / Unit</th>
                      <th scope="col" className="px-3 py-3 font-medium">Layanan</th>
                      <th scope="col" className="px-3 py-3 font-medium">PIC / Petugas</th>
                      <th scope="col" className="px-3 py-3 font-medium">Waktu</th>
                      <th scope="col" className="px-3 py-3 font-medium">Status</th>
                      <th scope="col" className="px-3 py-3 text-right font-medium">Bukti</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200/70">
                    {monitorRows.map((row) => (
                      <tr key={row.id} className="hover:bg-slate-50/70">
                        <td className="px-3 py-3">
                          <p className="font-medium text-slate-900">{row.area}</p>
                          <p className="text-xs text-slate-500">{row.site}</p>
                        </td>
                        <td className="px-3 py-3 text-xs">{serviceLabel.get(row.service) ?? row.service}</td>
                        <td className="px-3 py-3">{row.person}</td>
                        <td className="px-3 py-3 font-mono text-xs tabular-nums text-slate-500">{row.time} {portalZone}</td>
                        <td className="px-3 py-3"><Badge className={toneStyles[row.tone]}>{row.status}</Badge></td>
                        <td className="px-3 py-3 text-right">
                          <Button variant="outline" size="sm" onClick={() => openProof(row)}>Detail</Button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <EmptyState title="Tidak ada aktivitas untuk filter ini" description="Ubah fokus atau lokasi untuk melihat data lain." />
            )}
          </Card>
        </section>

        <aside className="flex flex-col gap-5 lg:col-span-4">
          <Card className="border-slate-200 p-4 shadow-sm">
            <h2 className="mb-4 flex items-center gap-2 text-base font-semibold text-slate-900">
              <Building2 className="size-4 text-[#155EEF]" aria-hidden="true" /> Ringkasan Layanan
            </h2>
            <div className="flex flex-col gap-4">
              <div className="flex flex-col gap-1.5">
                <div className="flex items-center justify-between text-xs">
                  <span>Cleaning Checklist</span>
                  <span className="font-mono tabular-nums text-[#15803D]">{stats.cleaningDone}/{stats.cleaningAssigned}</span>
                </div>
                <div className="h-2 overflow-hidden rounded-full bg-slate-100">
                  <div className="h-full rounded-full bg-[#15803D]" style={{ width: `${cleaningPct}%` }} />
                </div>
              </div>
              <div className="flex flex-col gap-1.5">
                <div className="flex items-center justify-between text-xs">
                  <span>Kehadiran Tepat Waktu</span>
                  <span className="font-mono tabular-nums text-[#155EEF]">{stats.onTimePct === null ? "—" : `${onTimePct}%`}</span>
                </div>
                <div className="h-2 overflow-hidden rounded-full bg-slate-100">
                  <div className="h-full rounded-full bg-[#155EEF]" style={{ width: `${stats.onTimePct === null ? 0 : onTimePct}%` }} />
                </div>
              </div>
              <div className="flex items-center justify-between rounded-md bg-slate-50 px-3 py-2 text-xs">
                <span>Patroli tercatat</span>
                <span className="font-mono tabular-nums text-slate-700">{stats.patrolScans}</span>
              </div>
            </div>
          </Card>

          <Card className="border-slate-200 p-4 shadow-sm">
            <h2 className="mb-3 flex items-center gap-2 text-base font-semibold text-slate-900">
              <AlertTriangle className="size-4 text-[#B45309]" aria-hidden="true" /> Temuan & Eskalasi
            </h2>
            {findings.length || stats.openIssues > findings.length ? (
              <ul className="divide-y divide-slate-200/70">
                {findings.map((item) => (
                  <li key={item.id} className="py-2.5">
                    <div className="flex items-start justify-between gap-2">
                      <p className="text-sm font-medium">{item.location ?? item.office_name}</p>
                      <Badge variant={item.status === "insiden" ? "danger" : "warning"}>{item.status}</Badge>
                    </div>
                    <p className="mt-1 text-xs text-slate-500">{item.detail}{item.resolution ? ` · ${item.resolution}` : ""}</p>
                  </li>
                ))}
                {stats.openIssues > findings.length ? (
                  <li className="py-2.5">
                    <div className="flex items-start justify-between gap-2">
                      <p className="text-sm font-medium">Isu cleaning terbuka</p>
                      <Badge variant="warning">{stats.openIssues - findings.length}</Badge>
                    </div>
                    <p className="mt-1 text-xs text-slate-500">Dikelola oleh tim WSAMS.</p>
                  </li>
                ) : null}
              </ul>
            ) : (
              <p className="text-sm text-slate-500">Tidak ada temuan terbuka pada filter ini.</p>
            )}
          </Card>
        </aside>
      </div>

      <details className="rounded-lg border border-slate-200 bg-white">
        <summary className="cursor-pointer px-5 py-4 text-sm font-medium">
          Detail kontrak, personel, dan laporan
          <span className="ml-2 text-xs font-normal text-slate-500">Data tetap dibatasi pada cakupan kontrak Anda.</span>
        </summary>
        <div className="space-y-6 border-t border-slate-200 p-4 sm:p-5">{detailSections}</div>
      </details>

      <Dialog open={proof !== null} onOpenChange={(open) => { if (!open) setProof(null); }}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle>{proof?.title ?? "Detail Lapangan"}</DialogTitle>
            <DialogDescription>Informasi lapangan yang diizinkan tampil di portal klien.</DialogDescription>
          </DialogHeader>
          <div className="flex flex-col gap-2 rounded-md border border-slate-200 bg-slate-50 p-4 text-sm text-slate-700">
            {proof?.meta.map((line) => <p key={line}>{line}</p>)}
          </div>
          <p className="text-xs text-slate-500">
            {proof?.evidence
              ? "Bukti disimpan dan diverifikasi oleh tim WSAMS. Portal klien menampilkan metadata, bukan gambar mentah."
              : "Gambar bukti tidak disediakan di portal klien, sesuai kebijakan privasi dan keamanan data."}
          </p>
        </DialogContent>
      </Dialog>
    </div>
  );
}
