"use client";

import { useReportScope } from "./shared";
import { useQuery } from "@tanstack/react-query";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense } from "react";

import { PageHeader } from "@/components/shared/page-header";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { Alert, LoadingBlock } from "@/components/ui/feedback";
import { Select } from "@/components/ui/select";
import { useSession } from "@/hooks/use-session";
import { api } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import type {
  Office,
  Organization,
  Paginated,
  ReportMode,
} from "@/lib/api/types";
import { cn } from "@/lib/utils";

import { MonitoringView } from "./monitoring-view";
import { RekapView, type GroupBy } from "./rekap-view";
import { TataKelolaView } from "./tata-kelola-view";

const MODE_LABELS: Record<ReportMode, string> = {
  monitoring: "Monitoring Operasional",
  rekap: "Rekap",
  "tata-kelola": "Tata kelola",
};

const GROUP_OPTIONS: Array<{ value: GroupBy; label: string }> = [
  { value: "day", label: "Hari" },
  { value: "month", label: "Bulan" },
  { value: "employee", label: "Personel" },
  { value: "department", label: "Divisi" },
  { value: "office", label: "Lokasi operasional" },
  { value: "status", label: "Status" },
];

type ServiceLine = "security" | "cleaning" | "manpower";

async function loadOptions<T>(path: string) {
  const first = await api.get<Paginated<T>>(path, {
    params: { page_size: 100 },
  });
  const items = [...first.items];
  for (let page = 2; page <= first.pages; page++) {
    const result = await api.get<Paginated<T>>(path, {
      params: { page_size: 100, page },
    });
    items.push(...result.items);
  }
  return { ...first, items };
}

function ReportsRouter() {
  const { session } = useSession();
  const router = useRouter();
  const searchParams = useSearchParams();
  const modes = session?.permissions.reports_modes ?? [];
  const source = session?.permissions.reports_monitoring_source;
  const isSuperAdmin = Boolean(session?.permissions.is_super_admin);
  const organizationIds = session?.permissions.organization_ids ?? [];

  const requestedMode = searchParams.get("mode") as ReportMode | null;
  const activeMode: ReportMode | undefined =
    requestedMode && modes.includes(requestedMode) ? requestedMode : modes[0];

  const get = (key: string) => searchParams.get(key) ?? "";
  const organizationId = get("organization_id");
  const officeId = activeMode === "tata-kelola" ? "" : get("office_id");
  const serviceLine = get("service_line");
  const days = [7, 14, 30].includes(Number(get("days")))
    ? Number(get("days"))
    : 7;
  const targetDate = get("target_date");
  const dateFrom = get("date_from");
  const dateTo = get("date_to");
  const canViewPeople = Boolean(
    session?.permissions.permissions["reports.personal_detail"],
  );
  const groupOptions = GROUP_OPTIONS.filter(
    ({ value }) => canViewPeople || !["employee", "department"].includes(value),
  );
  const rawGroupBy = get("group_by");
  const groupBy: GroupBy = groupOptions.some(
    (option) => option.value === rawGroupBy,
  )
    ? (rawGroupBy as GroupBy)
    : "day";
  const attendanceStatus = get("attendance_status");

  function setParams(changes: Record<string, string>) {
    const next = new URLSearchParams(searchParams.toString());
    for (const [key, value] of Object.entries(changes)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    const suffix = next.toString();
    router.replace(suffix ? `/reports?${suffix}` : "/reports");
  }

  function preset(value: string) {
    const today = new Date(
      new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Jakarta" }).format(
        new Date(),
      ) + "T00:00:00Z",
    );
    const shift = (n: number) =>
      new Date(today.getTime() + n * 86400000).toISOString().slice(0, 10);
    const monday = -((today.getUTCDay() + 6) % 7);
    const first = 1 - today.getUTCDate();
    const lastMonth = new Date(shift(first - 1)).getUTCDate();
    const ranges: Record<string, [number, number]> = {
      today: [0, 0],
      yesterday: [-1, -1],
      week: [monday, 0],
      previousWeek: [monday - 7, monday - 1],
      month: [first, 0],
      previousMonth: [first - lastMonth, first - 1],
    };
    if (ranges[value])
      setParams({
        date_from: shift(ranges[value][0]),
        date_to: shift(ranges[value][1]),
      });
  }

  function changeMode(mode: ReportMode) {
    const next = new URLSearchParams();
    next.set("mode", mode);
    if (organizationId) next.set("organization_id", organizationId);
    if (mode !== "tata-kelola" && officeId) next.set("office_id", officeId);
    router.push(`/reports?${next.toString()}`);
  }

  const scope = useReportScope();
  const officesQuery = useQuery({
    queryKey: ["offices", "reports-options", scope],
    queryFn: () => loadOptions<Office>(endpoints.offices.list),
    enabled: activeMode === "monitoring" || activeMode === "rekap",
  });

  const showOrganizationFilter =
    isSuperAdmin || (organizationIds.length > 1 && source !== "client_portal");
  const organizationsQuery = useQuery({
    queryKey: ["organizations", "reports-options", scope],
    queryFn: () => loadOptions<Organization>(endpoints.organizations.list),
    enabled: showOrganizationFilter && Boolean(activeMode),
  });

  if (!activeMode || (activeMode === "monitoring" && !source)) {
    return (
      <div className="space-y-5">
        <PageHeader
          title="Laporan"
          description="Laporan operasional dan tata kelola sesuai hak akses Anda."
        />
        <Alert variant="destructive">
          Anda tidak memiliki akses ke tab Laporan.
        </Alert>
      </div>
    );
  }

  const officeOptions = (officesQuery.data?.items ?? []).filter(
    (office) => !organizationId || office.organization_id === organizationId,
  );
  const organizationOptions = organizationsQuery.data?.items ?? [];
  const showServiceLineFilter =
    activeMode === "monitoring" && source === "summary";
  const showMonitoringFilters =
    activeMode === "monitoring" && source === "summary";
  const showRekapFilters = activeMode === "rekap";

  const activeChips: Array<{ key: string; label: string; value: string }> = [
    ...(showOrganizationFilter && organizationId
      ? [
          {
            key: "organization_id",
            label: "Organisasi",
            value:
              organizationOptions.find((item) => item.id === organizationId)
                ?.name ?? organizationId,
          },
        ]
      : []),
    ...(officeId
      ? [
          {
            key: "office_id",
            label: "Lokasi operasional",
            value:
              officeOptions.find((item) => item.id === officeId)?.name ??
              officeId,
          },
        ]
      : []),
    ...(showServiceLineFilter && serviceLine
      ? [{ key: "service_line", label: "Lini layanan", value: serviceLine }]
      : []),
    ...(showMonitoringFilters && targetDate
      ? [{ key: "target_date", label: "Tanggal", value: targetDate }]
      : []),
    ...(showMonitoringFilters && days !== 7
      ? [{ key: "days", label: "Tren", value: days + " hari" }]
      : []),
    ...(showRekapFilters && dateFrom
      ? [{ key: "date_from", label: "Dari", value: dateFrom }]
      : []),
    ...(showRekapFilters && dateTo
      ? [{ key: "date_to", label: "Sampai", value: dateTo }]
      : []),
    ...(showRekapFilters && attendanceStatus
      ? [{ key: "attendance_status", label: "Status", value: attendanceStatus }]
      : []),
  ];

  return (
    <div className="space-y-5">
      {officesQuery.isError || organizationsQuery.isError ? (
        <Alert variant="destructive">
          Pilihan filter gagal dimuat.{" "}
          <button
            onClick={() => {
              if (officesQuery.isError) void officesQuery.refetch();
              if (organizationsQuery.isError) void organizationsQuery.refetch();
            }}
          >
            Coba lagi
          </button>
        </Alert>
      ) : null}
      <PageHeader
        title="Laporan"
        description="Analisis kehadiran dan operasional"
        actions={<Badge variant="info">{MODE_LABELS[activeMode]}</Badge>}
      />

      <Card className="rounded-md border-slate-200 shadow-sm">
        <CardContent className="flex flex-wrap items-center justify-between gap-4 p-4">
          {modes.length > 1 ? (
            <div
              role="tablist"
              aria-label="Mode Laporan"
              className="flex flex-wrap gap-1 rounded bg-muted p-1"
            >
              {modes.map((mode) => (
                <button
                  key={mode}
                  type="button"
                  role="tab"
                  aria-selected={activeMode === mode}
                  onClick={() => changeMode(mode)}
                  className={cn(
                    "rounded px-4 py-1.5 text-sm font-medium transition-colors",
                    activeMode === mode
                      ? "bg-background text-primary shadow-sm"
                      : "text-muted-foreground hover:text-foreground",
                  )}
                >
                  {MODE_LABELS[mode]}
                </button>
              ))}
            </div>
          ) : null}

          <div className="flex flex-wrap items-center gap-3">
            {showOrganizationFilter ? (
              <Select
                aria-label="Pilih organisasi"
                value={organizationId}
                onChange={(event) =>
                  setParams({
                    organization_id: event.target.value,
                    office_id: "",
                  })
                }
                className="w-full sm:w-52"
              >
                <option value="">Semua organisasi</option>
                {organizationOptions.map((option) => (
                  <option key={option.id} value={option.id}>
                    {option.name}
                  </option>
                ))}
              </Select>
            ) : null}

            {activeMode !== "tata-kelola" ? (
              <Select
                aria-label="Pilih lokasi operasional"
                value={officeId}
                onChange={(event) =>
                  setParams({ office_id: event.target.value })
                }
                className="w-full sm:w-56"
              >
                <option value="">Semua lokasi operasional</option>
                {officeOptions.map((option) => (
                  <option key={option.id} value={option.id}>
                    {option.name}
                  </option>
                ))}
              </Select>
            ) : null}

            {showServiceLineFilter ? (
              <Select
                aria-label="Filter lini layanan"
                value={serviceLine}
                onChange={(event) =>
                  setParams({ service_line: event.target.value })
                }
                className="w-full sm:w-44"
              >
                <option value="">Semua lini layanan</option>
                <option value="security">Security</option>
                <option value="cleaning">Cleaning</option>
                <option value="manpower">Manpower</option>
              </Select>
            ) : null}

            {showMonitoringFilters ? (
              <>
                <Select
                  aria-label="Rentang hari"
                  value={String(days)}
                  onChange={(event) => setParams({ days: event.target.value })}
                  className="w-full sm:w-32"
                >
                  <option value="7">7 hari</option>
                  <option value="14">14 hari</option>
                  <option value="30">30 hari</option>
                </Select>
                <input
                  type="date"
                  aria-label="Tanggal ringkasan"
                  value={targetDate}
                  onChange={(event) =>
                    setParams({ target_date: event.target.value })
                  }
                  className="h-9 rounded-md border border-input bg-background px-2 text-sm"
                />
              </>
            ) : null}

            {showRekapFilters ? (
              <>
                <Select
                  aria-label="Periode cepat"
                  value=""
                  onChange={(e) => preset(e.target.value)}
                  className="w-full sm:w-44"
                >
                  <option value="" disabled>
                    {dateFrom || dateTo ? "Pilih periode" : "Bulan berjalan"}
                  </option>
                  <option value="today">Hari ini</option>
                  <option value="yesterday">Kemarin</option>
                  <option value="week">Minggu ini</option>
                  <option value="previousWeek">Minggu lalu</option>
                  <option value="month">Bulan ini</option>
                  <option value="previousMonth">Bulan lalu</option>
                </Select>
                <input
                  type="date"
                  aria-label="Tanggal mulai"
                  value={dateFrom}
                  onChange={(event) =>
                    setParams({ date_from: event.target.value })
                  }
                  className="h-9 rounded-md border border-input bg-background px-2 text-sm"
                />
                <input
                  type="date"
                  aria-label="Tanggal akhir"
                  value={dateTo}
                  onChange={(event) =>
                    setParams({ date_to: event.target.value })
                  }
                  className="h-9 rounded-md border border-input bg-background px-2 text-sm"
                />
                <Select
                  aria-label="Pengelompokan rekap"
                  value={groupBy}
                  onChange={(event) =>
                    setParams({ group_by: event.target.value })
                  }
                  className="w-full sm:w-44"
                >
                  {groupOptions.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </Select>
                <Select
                  aria-label="Status kehadiran"
                  value={attendanceStatus}
                  onChange={(event) =>
                    setParams({ attendance_status: event.target.value })
                  }
                  className="w-full sm:w-40"
                >
                  <option value="">Semua status</option>
                  <option value="present">Tepat waktu</option>
                  <option value="late">Terlambat</option>
                  <option value="pending_review">Perlu tinjauan</option>
                  <option value="rejected">Ditolak</option>
                </Select>
              </>
            ) : null}
          </div>

          <button
            type="button"
            className="text-sm font-medium text-primary"
            onClick={() => router.replace("/reports?mode=" + activeMode)}
          >
            Reset filter
          </button>
          {activeChips.length ? (
            <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
              {activeChips.map((chip) => (
                <button
                  key={chip.key}
                  type="button"
                  onClick={() =>
                    setParams(
                      chip.key === "organization_id"
                        ? { organization_id: "", office_id: "" }
                        : { [chip.key]: "" },
                    )
                  }
                  className="rounded-full bg-secondary px-2 py-0.5"
                >
                  {chip.label}: {chip.value} ×
                </button>
              ))}
            </div>
          ) : null}
        </CardContent>
      </Card>

      {activeMode === "monitoring" && source ? (
        <MonitoringView
          allowDetails={canViewPeople}
          key={searchParams.toString()}
          source={source === "client_portal" ? "client_portal" : "summary"}
          filters={{
            organizationId,
            officeId,
            serviceLine: serviceLine as ServiceLine | "",
            days,
            targetDate,
          }}
        />
      ) : null}
      {activeMode === "rekap" ? (
        <RekapView
          key={searchParams.toString()}
          allowDetails={canViewPeople}
          userId={session?.permissions.user_id ?? ""}
          canExport={Boolean(
            session?.permissions.permissions["reports.export"],
          )}
          filters={{
            dateFrom,
            dateTo,
            groupBy,
            organizationId,
            officeId,
            attendanceStatus,
          }}
        />
      ) : null}
      {activeMode === "tata-kelola" ? (
        <TataKelolaView organizationId={organizationId} />
      ) : null}
    </div>
  );
}

export default function ReportsPage() {
  return (
    <Suspense fallback={<LoadingBlock label="Memuat laporan..." />}>
      <ReportsRouter />
    </Suspense>
  );
}
