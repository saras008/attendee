"use client";

import { stepUp } from "@/lib/auth/passkeys";
import { Operations, Overtime } from "./operations";
import { PersonnelExport } from "./personnel-export";
import { PhotoExport } from "./photo-export";
import { Editions } from "./editions";
import { useSession } from "@/hooks/use-session";
import { PersonalViews } from "./personal-views";
import { useReportScope } from "./shared";
import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  BadgeCheck,
  Clock,
  Download,
  Users,
} from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Alert, EmptyState, LoadingBlock } from "@/components/ui/feedback";
import { api, apiDownload, ApiError } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import type { ReportData } from "@/lib/api/types";

import { KpiGrid, type Kpi } from "./shared";

export type GroupBy =
  | "day"
  | "month"
  | "employee"
  | "department"
  | "office"
  | "status";

export type RekapFilters = {
  dateFrom: string;
  dateTo: string;
  groupBy: GroupBy;
  organizationId: string;
  officeId: string;
  attendanceStatus: string;
};

const GROUP_LABELS: Record<GroupBy, string> = {
  day: "Hari",
  month: "Bulan",
  employee: "Personel",
  department: "Divisi",
  office: "Lokasi operasional",
  status: "Status",
};

const METRIC_COLUMNS: Array<{ key: string; label: string }> = [
  { key: "total", label: "Total" },
  { key: "total_present", label: "Total hadir" },
  { key: "present", label: "Tepat waktu" },
  { key: "late", label: "Terlambat" },
  { key: "pending_review", label: "Perlu tinjauan" },
  { key: "approved", label: "Disetujui" },
  { key: "rejected", label: "Ditolak" },
  { key: "early_departures", label: "Pulang awal" },
  { key: "overtime_entries", label: "Lembur" },
  { key: "work_minutes", label: "Menit kerja" },
  { key: "average_late_minutes", label: "Rata-rata telat (menit)" },
];

export function RekapView({
  filters,
  canExport,
  allowDetails,
  userId,
}: {
  filters: RekapFilters;
  canExport: boolean;
  allowDetails: boolean;
  userId: string;
}) {
  const [exportError, setExportError] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);

  const params: Record<string, string> = {
    group_by: filters.groupBy,
    ...(filters.dateFrom ? { date_from: filters.dateFrom } : {}),
    ...(filters.dateTo ? { date_to: filters.dateTo } : {}),
    ...(filters.organizationId
      ? { organization_id: filters.organizationId }
      : {}),
    ...(filters.officeId ? { office_id: filters.officeId } : {}),
    ...(filters.attendanceStatus
      ? { attendance_status: filters.attendanceStatus }
      : {}),
  };

  const roles = useSession().session?.permissions.roles ?? [];
  const official =
    allowDetails &&
    roles.some((r) =>
      [
        "super_admin",
        "hr_admin",
        "office_admin",
        "auditor",
        "supervisor",
        "korlap",
      ].includes(r),
    );
  const [documents, setDocuments] = useState(false);
  const [view, setView] = useState("Ringkasan");
  const scope = useReportScope();
  const query = useQuery({
    enabled: !documents,
    refetchOnWindowFocus: false,
    queryKey: ["reports", scope, "attendance", params, allowDetails],
    queryFn: () =>
      api.get<ReportData>(endpoints.reports.attendance, {
        params: allowDetails ? { ...params, include_detail: true } : params,
      }),
  });

  const data = query.data;
  const summary = data?.summary;
  const kpis: Kpi[] = [
    {
      label: "Total catatan",
      value: summary ? String(summary.total ?? 0) : "—",
      sub: data ? `${data.date_from} s.d. ${data.date_to}` : "Menunggu data",
      icon: Users,
      tone: "primary",
    },
    {
      label: "Total hadir",
      value: summary ? String(summary.total_present ?? 0) : "—",
      sub:
        summary?.punctuality_rate == null
          ? "Ketepatan waktu —"
          : `${summary.punctuality_rate.toLocaleString("id-ID")}% tepat waktu`,
      icon: BadgeCheck,
      tone: "success",
    },
    {
      label: "Terlambat",
      value: summary ? String(summary.late ?? 0) : "—",
      sub:
        summary?.average_late_minutes == null || !summary.late
          ? "Rata-rata —"
          : `Rata-rata ${summary.average_late_minutes.toLocaleString("id-ID")} menit per kejadian`,
      icon: Clock,
      tone: "warning",
    },
    {
      label: "Perlu tinjauan",
      value: summary ? String(summary.pending_review ?? 0) : "—",
      sub:
        summary?.approved == null
          ? "Menunggu verifikasi"
          : `${summary.approved ?? 0} disetujui · ${summary?.rejected ?? 0} ditolak`,
      icon: AlertTriangle,
      tone: (summary?.pending_review ?? 0) > 0 ? "warning" : "success",
    },
  ];

  if (summary && summary.expected != null && !filters.attendanceStatus) {
    const percent = (v: number | null) =>
      v == null ? "—" : v.toLocaleString("id-ID") + "%";
    kpis[0] = {
      label: "Kewajiban hadir",
      value: String(summary.expected),
      sub: (summary.on_leave ?? 0) + " izin, sakit atau cuti",
      icon: Users,
      tone: "primary",
    };
    kpis[1].sub = (summary.present ?? 0) + " tepat waktu";
    kpis[3] = {
      label: "Alpa",
      value: String(summary.absent ?? 0),
      sub: (summary.pending_review ?? 0) + " perlu tinjauan",
      icon: AlertTriangle,
      tone: summary.absent ? "warning" : "primary",
    };
    kpis.push(
      {
        label: "Tingkat kehadiran",
        value: percent(summary.attendance_rate),
        sub: "Hadir sesuai jadwal ÷ wajib",
        icon: BadgeCheck,
        tone: "primary",
      },
      {
        label: "Ketepatan waktu",
        value: percent(summary.punctuality_rate),
        sub: "Tepat waktu ÷ total hadir",
        icon: Clock,
        tone: "success",
      },
    );
  }

  async function exportFile(format: "csv" | "xlsx") {
    setExporting(true);
    setExportError(null);
    try {
      const filename = `laporan-kehadiran-${filters.dateFrom || "terbaru"}-${filters.dateTo || "terbaru"}.${format}`;
      if (roles.includes("client_viewer")) await stepUp(true);
      await apiDownload(
        endpoints.reports.attendanceExport,
        format === "xlsx" ? { ...params, format } : params,
        filename,
      );
    } catch (error) {
      setExportError(
        error instanceof ApiError ? error.message : "Ekspor gagal.",
      );
    } finally {
      setExporting(false);
    }
  }

  if (documents && official)
    return (
      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-lg font-semibold">Dokumen resmi</h2>
          <Button variant="outline" onClick={() => setDocuments(false)}>
            Kembali ke rekap
          </Button>
        </div>
        <Editions
          office={filters.officeId}
          from={filters.dateFrom || data?.date_from || ""}
          to={filters.dateTo || data?.date_to || ""}
        />
      </div>
    );
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <button
          className="text-sm text-primary"
          disabled={query.isFetching}
          onClick={() => void query.refetch()}
        >
          Muat ulang{" "}
          {data?.generated_at
            ? "· " + new Date(data.generated_at).toLocaleString("id-ID")
            : ""}
        </button>
        {official && (
          <Button
            size="sm"
            variant="outline"
            onClick={() => setDocuments(true)}
          >
            Dokumen resmi & unduhan
          </Button>
        )}
      </div>
      {query.isError ? (
        <Alert variant="destructive">
          {query.error instanceof ApiError
            ? query.error.message
            : "Rekap kehadiran tidak dapat dimuat."}
        </Alert>
      ) : null}
      {exportError ? <Alert variant="destructive">{exportError}</Alert> : null}
      {query.isPending ? (
        <LoadingBlock label="Memuat rekap kehadiran..." />
      ) : null}

      {data ? (
        <>
          <KpiGrid kpis={kpis} />
          {summary && (
            <div className="grid gap-4 lg:grid-cols-2">
              <Card className="space-y-3 p-4">
                <h3 className="font-semibold">Komposisi catatan</h3>
                {(
                  [
                    ["present", "Tepat waktu", "bg-emerald-600"],
                    ["late", "Terlambat", "bg-amber-500"],
                    ["pending_review", "Perlu tinjauan", "bg-indigo-500"],
                    ["rejected", "Ditolak", "bg-red-600"],
                  ] as const
                )
                  .filter(([key]) => summary[key] != null)
                  .map(([key, label, color]) => (
                    <div
                      key={key}
                      className="grid grid-cols-[7rem_1fr_auto] items-center gap-3 text-xs"
                    >
                      <span>{label}</span>
                      <div className="h-2 rounded bg-muted">
                        <div
                          className={"h-2 rounded " + color}
                          style={{
                            width:
                              Math.min(
                                100,
                                (100 * (summary[key] ?? 0)) /
                                  (summary.total || 1),
                              ) + "%",
                          }}
                        />
                      </div>
                      <strong>{summary[key]}</strong>
                    </div>
                  ))}
              </Card>
              <Card className="min-w-0 space-y-3 p-4">
                <h3 className="font-semibold">
                  Total hadir per {GROUP_LABELS[filters.groupBy].toLowerCase()}
                </h3>
                <div className="max-h-36 space-y-2 overflow-auto">
                  {data.rows.length === 0
                    ? "Belum ada data."
                    : data.rows.map((row) => (
                        <div
                          className="grid grid-cols-[minmax(0,1fr)_2fr_auto] items-center gap-2 text-xs"
                          key={row.key}
                        >
                          <span className="truncate" title={row.label}>
                            {row.label}
                          </span>
                          <div className="h-2 rounded bg-muted">
                            <div
                              className="h-2 rounded bg-sky-600"
                              style={{
                                width:
                                  (100 * (row.metrics.total_present ?? 0)) /
                                    (summary.total_present || 1) +
                                  "%",
                              }}
                            />
                          </div>
                          <b>{row.metrics.total_present ?? "—"}</b>
                        </div>
                      ))}
                </div>
              </Card>
            </div>
          )}
          <Card className="rounded-md border-slate-200 shadow-sm">
            <CardContent className="space-y-4 p-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="font-headline text-base font-semibold">
                    Rekap kehadiran
                  </h2>
                  <p className="text-xs text-muted-foreground">
                    Dikelompokkan per {GROUP_LABELS[filters.groupBy]} ·{" "}
                    {data.date_from} s.d. {data.date_to}
                  </p>
                </div>
                {canExport && (
                  <div className="flex flex-wrap gap-2">
                    {allowDetails && filters.officeId && <PhotoExport key={filters.officeId} office={filters.officeId} anchor={data.date_from} />}
                    {allowDetails && <PersonnelExport filters={filters} />}
                    <Button
                      disabled={exporting}
                      onClick={() => void exportFile("xlsx")}
                    >
                      <Download aria-hidden="true" />
                      Ekspor Excel
                    </Button>
                    <Button
                      variant="outline"
                      onClick={() => void exportFile("csv")}
                      disabled={exporting}
                    >
                      <Download aria-hidden="true" className="mr-2 size-4" />
                      {exporting ? "Mengekspor..." : "Ekspor CSV"}
                    </Button>
                  </div>
                )}
              </div>

              {
                <div
                  className="flex flex-wrap gap-2"
                  role="group"
                  aria-label="Tampilan Rekap"
                >
                  {[
                    "Ringkasan",
                    ...(allowDetails && data.detail
                      ? [
                          "Personel",
                          "Matriks",
                          "Detail",
                          "Kedisiplinan",
                          "Lembur",
                          "BKO",
                        ]
                      : []),
                    "Layanan & SLA",
                  ].map((label) => (
                    <Button
                      type="button"
                      key={label}
                      variant={view === label ? "default" : "outline"}
                      aria-pressed={view === label}
                      size="sm"
                      onClick={() => setView(label)}
                    >
                      {label}
                    </Button>
                  ))}
                </div>
              }
              {view === "Layanan & SLA" || (view === "BKO" && allowDetails) ? (
                <Operations params={params} bko={view === "BKO"} />
              ) : view === "Lembur" && allowDetails && data.detail ? (
                <Overtime data={data.detail} />
              ) : view !== "Ringkasan" && allowDetails && data.detail ? (
                <PersonalViews
                  summary={data.summary}
                  key={view}
                  view={view}
                  data={data.detail}
                  userId={userId}
                />
              ) : data.rows.length ? (
                <div className="w-full overflow-x-auto">
                  <table className="w-full whitespace-nowrap text-left text-sm [&_th]:px-3 [&_td]:px-3">
                    <caption className="sr-only">
                      Rekap kehadiran menurut {GROUP_LABELS[filters.groupBy]}
                    </caption>
                    <thead>
                      <tr className="border-b text-xs text-muted-foreground">
                        <th scope="col" className="pb-2 font-medium">
                          {GROUP_LABELS[filters.groupBy]}
                        </th>
                        {METRIC_COLUMNS.filter(({ key }) =>
                          Object.hasOwn(data.summary, key),
                        ).map((column) => (
                          <th
                            key={column.key}
                            scope="col"
                            className="pb-2 text-right font-medium"
                          >
                            {column.label}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y">
                      {data.rows.map((row) => (
                        <tr key={row.key}>
                          <td className="py-3 font-medium">{row.label}</td>
                          {METRIC_COLUMNS.filter(({ key }) =>
                            Object.hasOwn(data.summary, key),
                          ).map((column) => (
                            <td
                              key={column.key}
                              className="py-3 text-right tabular-nums"
                            >
                              {row.metrics[column.key] ?? 0}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <EmptyState
                  title="Belum ada catatan kehadiran"
                  description="Ubah rentang tanggal atau filter untuk melihat rekap."
                />
              )}

              {data.metric_definitions &&
              Object.keys(data.metric_definitions).length ? (
                <details className="text-xs text-muted-foreground">
                  <summary className="cursor-pointer font-medium">
                    Cara menghitung indikator
                  </summary>
                  <ul className="mt-2 list-disc space-y-1 pl-5">
                    {Object.entries(data.metric_definitions).map(
                      ([key, definition]) => (
                        <li key={key}>
                          <strong>{key}</strong>: {definition}
                        </li>
                      ),
                    )}
                  </ul>
                </details>
              ) : null}
            </CardContent>
          </Card>
        </>
      ) : null}
    </div>
  );
}
