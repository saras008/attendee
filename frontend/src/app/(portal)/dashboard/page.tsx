"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Clock3, RefreshCw } from "lucide-react";
import { useRef, useState } from "react";

import { PageHeader } from "@/components/shared/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Alert, LoadingBlock } from "@/components/ui/feedback";
import { Select } from "@/components/ui/select";
import { useSession } from "@/hooks/use-session";
import { api } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import { useSummaryFilters } from "@/lib/dashboard-context";
import { DEFAULT_TIMEZONE, resolveTimeZone, timestampIn, zoneLabel } from "@/lib/timezone";
import { cn, toQueryString } from "@/lib/utils";

import { AttendanceBySite } from "./attendance-by-site";
import { AttendanceTrend } from "./attendance-trend";
import { CoverageCard } from "./coverage-card";
import { LeaveQueueCard } from "./leave-queue";
import { mergeSummary, type RosterStatusKey, type SectionPayload, type SummaryAlert } from "./model";
import { RecentActivityCard } from "./recent-activity-card";
import { SiteOverview } from "./site-overview";
import { SummaryAlerts } from "./summary-alerts";
import { SummaryKpis } from "./summary-kpis";

export default function DashboardPage() {
  const { session, can } = useSession();
  const filters = useSummaryFilters();
  const [rosterStatus, setRosterStatus] = useState<RosterStatusKey>("scheduled");
  const [rosterPage, setRosterPage] = useState<number | null>(null);
  const [rosterOpen, setRosterOpen] = useState(false);
  const rosterDetails = useRef<HTMLDetailsElement>(null);
  const [activityPage, setActivityPage] = useState<number | null>(null);
  const permissions = session?.permissions;
  const allowed = can("dashboard.read");
  const scopeKey = [
    permissions?.user_id, permissions?.organization_ids, permissions?.office_ids, permissions?.roles,
    filters.organization, filters.service, filters.office, filters.date, filters.days, rosterPage,
  ];
  const baseParams = {
    office_id: filters.office || undefined,
    ...(filters.organization && { organization_id: filters.organization }),
    ...(filters.service && { service_line: filters.service }),
    ...(filters.date && { target_date: filters.date }),
    days: filters.days,
  };
  const liveQuery = useQuery({
    queryKey: ["dashboard-summary", "live", ...scopeKey],
    queryFn: ({ signal }) => api.get<SectionPayload>(endpoints.dashboard.summary, {
      params: { ...baseParams, sections: "live", ...(rosterPage != null && { roster_page: rosterPage }) }, signal,
    }),
    enabled: allowed,
    refetchInterval: 30_000,
    retry: false,
    placeholderData: keepPreviousData,
  });
  const queueQuery = useQuery({
    queryKey: ["dashboard-summary", "queue", ...scopeKey, activityPage],
    queryFn: ({ signal }) => api.get<SectionPayload>(endpoints.dashboard.summary, {
      params: { ...baseParams, sections: "queue", ...(activityPage != null && { activity_page: activityPage }) }, signal,
    }),
    enabled: allowed,
    refetchInterval: 60_000,
    retry: false,
    placeholderData: keepPreviousData,
  });
  const trendQuery = useQuery({
    queryKey: ["dashboard-summary", "trends", ...scopeKey],
    queryFn: ({ signal }) => api.get<SectionPayload>(endpoints.dashboard.summary, {
      params: { ...baseParams, sections: "trends" }, signal,
    }),
    enabled: allowed,
    refetchInterval: 300_000,
    retry: false,
    placeholderData: keepPreviousData,
  });

  const data = mergeSummary(liveQuery.data, queueQuery.data, trendQuery.data, activityPage == null);

  const zone = resolveTimeZone(data?.snapshot_timezone ?? DEFAULT_TIMEZONE);
  const formatter = timestampIn(zone);
  const zoneText = zoneLabel(zone);
  const failed = liveQuery.isError || queueQuery.isError || trendQuery.isError;
  const lastUpdated = Math.max(liveQuery.dataUpdatedAt, queueQuery.dataUpdatedAt, trendQuery.dataUpdatedAt);
  const attendanceHref = (status?: string, site = filters.office) => `/attendance/live${toQueryString({
    date: data?.snapshot_date, status, office_id: site,
    organization_id: filters.organization, all_organizations: !filters.organization && !site ? true : undefined,
    service_line: filters.service,
  })}`;
  const rosterRows = data?.roster_rows.filter((row) => rosterStatus === "scheduled" || row.status === rosterStatus) ?? [];
  const canReview = can("employees.read");
  const running = data?.running_shift;
  const updateFilters = (next: Partial<typeof filters>) => {
    filters.update(next);
    setActivityPage(null);
    setRosterPage(null);
  };
  const canOpenRoster = (alert: SummaryAlert) => {
    setRosterStatus((alert.roster_status as RosterStatusKey) ?? "scheduled");
    setRosterPage(null);
    setRosterOpen(true);
    const details = rosterDetails.current;
    if (details) details.querySelector("summary")?.focus();
  };
  const selectSite = (siteId: string) => updateFilters({ office: siteId });

  return (
    <div className="space-y-6">
      <PageHeader compact title="Ringkasan" description="Pemenuhan shift berjalan, kehadiran, dan pengajuan yang menunggu persetujuan Anda."
        actions={allowed ? (
            <div className="flex flex-wrap items-center gap-2">
              {data && <p className="flex items-center gap-1.5 rounded-full bg-slate-100 px-2.5 py-1 text-xs text-slate-600" role="status">
                <Clock3 aria-hidden="true" className={cn("size-3", failed ? "text-amber-700" : "text-emerald-700")} />
                {`Diperbarui ${formatter.format(new Date(data.generated_at))} ${zoneText}`}
              </p>}
              <Button type="button" variant="outline" onClick={() => {
                void liveQuery.refetch();
                void queueQuery.refetch();
                void trendQuery.refetch();
              }} disabled={liveQuery.isFetching || queueQuery.isFetching || trendQuery.isFetching}>
                <RefreshCw aria-hidden="true" className={cn("size-4", liveQuery.isFetching && "animate-spin")} /> Perbarui
              </Button>
            </div>
        ) : undefined} />
      {!allowed ? <p className="text-sm text-muted-foreground">{session ? "Ringkasan tidak tersedia untuk akun ini." : "Memuat sesi…"}</p> : <>
        <Card aria-label="Filter ringkasan" role="region" className="border-slate-200 bg-white shadow-sm">
          <CardContent className="p-4">
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-5 [&>div]:min-w-0">
              <div>
                <label htmlFor="summary-organization" className="mb-1 block text-sm font-medium">Organisasi</label>
                <Select id="summary-organization" value={filters.organization} onChange={(event) => {
                  updateFilters({ organization: event.target.value, office: "" });
                }}>
                  <option value="">Semua organisasi</option>
                  {filters.organization && !data && <option value={filters.organization}>Organisasi terpilih</option>}
                  {data?.organizations.map(({ id, name }) => <option key={id} value={id}>{name}</option>)}
                </Select>
              </div>
              <div>
                <label htmlFor="summary-service" className="mb-1 block text-sm font-medium">Lini layanan</label>
                <Select id="summary-service" value={filters.service} onChange={(event) => {
                  updateFilters({ service: event.target.value });
                }}>
                  <option value="">Semua layanan</option>
                  <option value="security">Sekuriti</option>
                  <option value="cleaning">Cleaning</option>
                  <option value="manpower">Manpower</option>
                </Select>
              </div>
              <div>
                <label htmlFor="summary-site" className="mb-1 block text-sm font-medium">Lokasi</label>
                <Select id="summary-site" value={filters.office} onChange={(event) => {
                  updateFilters({ office: event.target.value });
                }}>
                  <option value="">Semua lokasi</option>
                  {filters.office && !data && <option value={filters.office}>Lokasi terpilih</option>}
                  {data?.sites.map(({ id, name }) => <option key={id} value={id}>{name}</option>)}
                </Select>
              </div>
              <div>
                <label htmlFor="summary-date" className="mb-1 block text-sm font-medium">Tanggal</label>
                <input id="summary-date" type="date" value={filters.date}
                  max={running?.local_date}
                  onChange={(event) => updateFilters({ date: event.target.value })}
                  className="flex h-9 w-full rounded-md border border-slate-200 bg-white px-3 py-1 text-sm shadow-xs" />
              </div>
              <div>
                <label htmlFor="summary-period" className="mb-1 block text-sm font-medium">Periode tren</label>
                <Select id="summary-period" value={filters.days} onChange={(event) => {
                  updateFilters({ days: event.target.value as "7" | "30" });
                }}>
                  <option value="7">7 hari</option>
                  <option value="30">30 hari</option>
                </Select>
              </div>
            </div>
          </CardContent>
        </Card>
        {failed && <Alert variant="warning">
          <p>{data ? `Pembaruan gagal. Data tertunda sejak ${formatter.format(new Date(lastUpdated))} masih ditampilkan.` : "Ringkasan gagal dimuat."}</p>
          <Button variant="link" className="px-0" onClick={() => {
            void liveQuery.refetch(); void queueQuery.refetch(); void trendQuery.refetch();
          }}>Coba lagi</Button>
        </Alert>}
        {!data && (liveQuery.isPending || queueQuery.isPending || trendQuery.isPending) && <LoadingBlock label="Memuat ringkasan…" />}
        {data && <>
          <SummaryAlerts
            alerts={data.alerts}
            isHistorical={data.is_historical}
            visibleSiteCount={data.site_attendance.length}
            siteName={filters.office ? data.site_attendance[0]?.name : undefined}
            onOpenRoster={canOpenRoster}
          />
          <SummaryKpis data={data} zoneText={zoneText} canReview={canReview} attendanceHref={attendanceHref} />
          <CoverageCard
            data={data}
            zone={zone}
            rosterStatus={rosterStatus}
            rosterPage={rosterPage}
            rosterOpen={rosterOpen}
            rosterRows={rosterRows}
            rosterDetails={rosterDetails}
            setRosterStatus={setRosterStatus}
            setRosterPage={setRosterPage}
            setRosterOpen={setRosterOpen}
          />
          <SiteOverview data={data} selectedId={filters.office} onSelect={selectSite} />
          <AttendanceBySite data={data} onSelect={selectSite} />
          <AttendanceTrend days={data.attendance} />
          <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
            <LeaveQueueCard data={data} zone={zone} />
            <RecentActivityCard
              data={data}
              zone={zone}
              zoneText={zoneText}
              activityPage={activityPage}
              isPending={queueQuery.isPending}
              isError={queueQuery.isError}
              onActivityPageChange={setActivityPage}
              onRefetch={() => void queueQuery.refetch()}
            />
          </div>
        </>}
      </>}
    </div>
  );
}
