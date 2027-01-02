"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { RefreshCw } from "lucide-react";
import { useMemo, useRef, useState } from "react";

import { ServiceComplaints } from "@/components/dashboard/service-complaints";
import { OperationsCases } from "@/components/dashboard/operations-cases";
import { OperationsNotifications } from "@/components/OperationsNotifications";
import { Button } from "@/components/ui/button";
import { Alert, LoadingBlock } from "@/components/ui/feedback";
import { Select } from "@/components/ui/select";
import { SERVICE_LINE_LABELS } from "@/lib/operational-copy";
import { useOptions } from "@/components/layout/workspace";
import { useSession } from "@/hooks/use-session";
import { api } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import { useSummaryFilters } from "@/lib/dashboard-context";
import { DEFAULT_TIMEZONE, resolveTimeZone, timestampIn, zoneLabel } from "@/lib/timezone";
import { cn, toQueryString } from "@/lib/utils";

import { AttendanceBySite } from "./attendance-by-site";
import { AttendanceTrend } from "./attendance-trend";
import { PerformancePanel } from "./performance-panel";
import { ServicePanel, useServices } from "./service-panel";
import { CoverageCard } from "./coverage-card";
import { LeaveQueueCard } from "./leave-queue";
import { accessDenied, mergeSummary, type RosterSelection, type SectionPayload } from "./model";
import { RecentActivityCard } from "./recent-activity-card";
import { SiteOverview } from "./site-overview";
import { SummaryAlerts } from "./summary-alerts";
import { SectionFreshness } from "./section-freshness";
import { SosStatus, useSosSignal } from "./sos-signal";
import { SummaryKpis } from "./summary-kpis";

export default function DashboardPage() {
  const { session, can } = useSession();
  const permissions = session?.permissions;
  const options = useOptions();
  const scope = [permissions?.user_id, permissions?.organization_ids?.join(","), permissions?.office_ids?.join(","), permissions?.roles?.join(",")].join(":");
  const filters = useSummaryFilters(scope, options?.office_id ?? "");
  const scopeKey = [
    permissions?.user_id, permissions?.organization_ids, permissions?.office_ids, permissions?.roles,
    filters.organization, filters.service, filters.office, filters.date, filters.days,
  ];
  return <SummaryView key={JSON.stringify(scopeKey)} scopeKey={scopeKey} filters={filters}
    monitorSos={!!permissions?.roles?.some(role => ["super_admin", "hr_admin", "office_admin", "bujp_admin", "squad_leader", "korlap", "auditor"].includes(role))}
    allowed={can("dashboard.read")} canReview={can("employees.read")} hasSession={!!session} />;
}

function SummaryView({ filters, scopeKey, allowed, canReview, hasSession, monitorSos }: {
  filters: ReturnType<typeof useSummaryFilters>;
  scopeKey: unknown[];
  allowed: boolean;
  monitorSos: boolean;
  canReview: boolean;
  hasSession: boolean;
}) {
  const session = useSession();
  const roles = session.session?.permissions?.roles ?? [];
  const driverMonitor = session.can("driver.monitor");
  const handleCases = roles.some(role => ["super_admin", "hr_admin", "office_admin", "supervisor", "korlap"].includes(role))
    && !roles.some(role => ["auditor", "client_viewer"].includes(role));
  const [rosterStatus, setRosterStatus] = useState<RosterSelection>("scheduled");
  const [rosterPage, setRosterPage] = useState(1);
  const [rosterOpen, setRosterOpen] = useState(false);
  const rosterDetails = useRef<HTMLDetailsElement>(null);
  const [activityPage, setActivityPage] = useState<number | null>(null);
  const baseParams = {
    office_id: filters.office || undefined,
    ...(filters.organization && { organization_id: filters.organization }),
    ...(filters.service && { service_line: filters.service }),
    ...(filters.date && { target_date: filters.date }),
    days: filters.days,
  };
  const services = useServices(scopeKey, filters.office, filters.organization, allowed && roles.length > 0);
  const sos = useSosSignal({ scopeKey, params: {
    office_id: baseParams.office_id, organization_id: baseParams.organization_id, service_line: baseParams.service_line,
  } }, allowed && monitorSos);
  const liveQuery = useQuery({
    queryKey: ["dashboard-summary", "live", ...scopeKey, rosterStatus, rosterPage],
    queryFn: ({ signal }) => api.get<SectionPayload>(endpoints.dashboard.summary, {
      params: { ...baseParams, sections: "live", roster_status: rosterStatus, roster_page: rosterPage }, signal,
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

  const compactActivity = activityPage == null;
  const data = useMemo(
    () => mergeSummary(liveQuery.data, queueQuery.data, trendQuery.data, compactActivity),
    [liveQuery.data, queueQuery.data, trendQuery.data, compactActivity],
  );

  const available = data ?? queueQuery.data ?? trendQuery.data;
  const queue = queueQuery.data;
  const queueData = queue?.snapshot_date && {
    snapshot_date: queue.snapshot_date, period_start: trendQuery.data?.period_start ?? "",
    recent_activity: compactActivity ? queue.recent_activity?.slice(0, 5) ?? [] : queue.recent_activity ?? [],
    activity_pages: queue.activity_pages ?? 0,
    leave_queue: queue.leave_queue ?? [], leave_pending: queue.leave_pending ?? null,
  };
  const zone = resolveTimeZone(available?.snapshot_timezone ?? DEFAULT_TIMEZONE);
  const formatter = timestampIn(zone);
  const zoneText = zoneLabel(zone);
  const failed = liveQuery.isError || queueQuery.isError || trendQuery.isError;
  const options = useOptions();
  const attendanceHref = (status?: string, site = filters.office) => `/attendance/live${toQueryString({
    date: data?.snapshot_date, status, office_id: site,
    organization_id: filters.organization, all_organizations: !filters.organization && !site ? true : undefined,
    service_line: filters.service,
  })}`;
  const running = data?.running_shift;
  const updateFilters = filters.update;
  const lastPage = Math.max(1, liveQuery.data?.roster_pages ?? 0);
  if (liveQuery.data && !liveQuery.isPlaceholderData && rosterPage > lastPage) {
    setRosterPage(lastPage);
  }
  const lastActivityPage = Math.max(1, queueQuery.data?.activity_pages ?? 0);
  if (activityPage != null && queueQuery.data && !queueQuery.isPlaceholderData && activityPage > lastActivityPage) {
    setActivityPage(lastActivityPage);
  }
  const openRoster = (selection: RosterSelection) => {
    setRosterStatus(selection);
    setRosterPage(1);
    setRosterOpen(true);
  };
  const revoked = [liveQuery, queueQuery, trendQuery].some(({ error }) => accessDenied(error));
  const selectSite = (siteId: string) => updateFilters({ office: siteId });

  return (
    <div className="ops-dashboard space-y-4 sm:space-y-5">
      <header className="flex flex-col gap-3 border-b border-line pb-4 sm:flex-row sm:items-end sm:justify-between sm:pb-5">
        <div className="min-w-0">
          <h1 className="font-display text-[2.5rem] font-bold leading-[0.9] tracking-[-0.01em] text-ink sm:text-[2.75rem]">Ringkasan</h1>
          <p className="mt-1.5 max-w-2xl text-[13px] leading-5 text-ops-muted sm:mt-2 sm:text-sm sm:leading-6">
            Pemenuhan shift berjalan, kehadiran, dan pengajuan yang menunggu persetujuan Anda.
          </p>
        </div>
        {allowed && (
          <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
            {!revoked && data && (
              <p className="flex items-center gap-1.5 text-xs text-ops-muted" role="status">
                <span aria-hidden="true" className={cn("size-2 rounded-full", failed ? "bg-signal-amber" : "bg-jade")} />
                {`Kehadiran diperbarui ${formatter.format(new Date(data.generated_at))} ${zoneText}`}
              </p>
            )}
            <Button type="button" variant="outline" onClick={() => {
              void liveQuery.refetch();
              void queueQuery.refetch();
              void trendQuery.refetch();
            }} disabled={liveQuery.isFetching || queueQuery.isFetching || trendQuery.isFetching}
              className="h-9 rounded-[3px] border-line bg-white px-3 text-xs font-semibold text-ink shadow-none hover:bg-paper-2">
              <RefreshCw aria-hidden="true" className={cn("size-4", liveQuery.isFetching && "animate-spin")} /> Perbarui
            </Button>
          </div>
        )}
      </header>
      {allowed && !revoked && monitorSos && <SosStatus query={sos} formatter={formatter} zone={zoneText} />}
      {allowed && !revoked && <section aria-label="Pembaruan per bagian" className="grid gap-2 text-xs text-ops-muted sm:grid-cols-3">
        <SectionFreshness label="Kehadiran" query={liveQuery} formatter={formatter} zone={zoneText} />
        <SectionFreshness label="Antrean" query={queueQuery} formatter={formatter} zone={zoneText} />
        <SectionFreshness label="Tren" query={trendQuery} formatter={formatter} zone={zoneText} />
      </section>}
      {revoked ? <Alert variant="warning">
        Akses ringkasan untuk pilihan ini sudah tidak tersedia.
        <Button variant="link" onClick={filters.reset}>Atur ulang filter</Button>
      </Alert> : !allowed ? <p aria-busy={!hasSession} className="text-sm text-muted-foreground">{hasSession ? "Ringkasan tidak tersedia untuk akun ini." : "Memuat sesi…"}</p> : <>
        <section aria-label="Filter ringkasan" role="region"
          className="rounded-[4px] border border-line border-t-[3px] border-t-ink bg-white px-3.5 py-3 shadow-none sm:px-5 sm:py-4">
            <div className="grid grid-cols-2 gap-x-3 gap-y-2.5 sm:gap-y-3 lg:grid-cols-5 [&>div]:min-w-0">
              <div>
                <label htmlFor="summary-organization" className="mb-1.5 block text-[11px] font-semibold text-ops-muted">Organisasi</label>
                <Select className="ops-field" id="summary-organization" value={filters.organization} onChange={(event) => {
                  updateFilters({ organization: event.target.value, office: "" });
                }}>
                  <option value="">Semua organisasi</option>
                  {filters.organization && !available && <option value={filters.organization}>Organisasi terpilih</option>}
                  {available?.organizations?.map(({ id, name }) => <option key={id} value={id}>{name}</option>)}
                </Select>
              </div>
              <div>
                <label htmlFor="summary-service" className="mb-1.5 block text-[11px] font-semibold text-ops-muted">Lini layanan</label>
                <Select className="ops-field" id="summary-service" value={filters.service} onChange={(event) => {
                  updateFilters({ service: event.target.value });
                }}>
                  <option value="">Semua layanan</option>
                  {Object.entries(SERVICE_LINE_LABELS).filter(([line]) => !roles.length || services.data?.some(s => s.service_line === line)).map(([value, label]) => (
                    <option key={value} value={value}>{label}</option>
                  ))}
                </Select>
              </div>
              <div>
                <label htmlFor="summary-site" className="mb-1.5 block text-[11px] font-semibold text-ops-muted">Lokasi</label>
                <Select className="ops-field" id="summary-site" value={filters.office} onChange={(event) => {
                  updateFilters({ office: event.target.value });
                }}>
                  <option value="">Semua lokasi</option>
                  {filters.office && !available && <option value={filters.office}>Lokasi terpilih</option>}
                  {available?.sites?.map(({ id, name }) => <option key={id} value={id}>{name}</option>)}
                </Select>
              </div>
              <div>
                <label htmlFor="summary-date" className="mb-1.5 block text-[11px] font-semibold text-ops-muted">Tanggal</label>
                <input id="summary-date" type="date" value={filters.date}
                  max={running?.local_date}
                  onChange={(event) => updateFilters({ date: event.target.value })}
                  className="ops-field" />
              </div>
              <div>
                <label htmlFor="summary-period" className="mb-1.5 block text-[11px] font-semibold text-ops-muted">Periode tren</label>
                <Select className="ops-field" id="summary-period" value={filters.days} onChange={(event) => {
                  updateFilters({ days: event.target.value as "7" | "30" });
                }}>
                  <option value="7">7 hari</option>
                  <option value="30">30 hari</option>
                </Select>
              </div>
            </div>
        </section>
        {failed && <Alert variant="warning" className="rounded-[4px] border-signal-amber/40 bg-amber-soft">
          <p>{data ? "Sebagian ringkasan gagal dimuat." : "Ringkasan gagal dimuat."}</p>
          <Button variant="link" className="h-auto px-0 text-primary" onClick={() => {
            void liveQuery.refetch(); void queueQuery.refetch(); void trendQuery.refetch();
          }}>Coba lagi</Button>
        </Alert>}
        {!data && liveQuery.isPending && <LoadingBlock label="Memuat ringkasan…" />}
        {data && <>
          <SummaryAlerts
            generatedAt={data.generated_at}
            alerts={data.alerts}
            isHistorical={data.is_historical}
            visibleSiteCount={data.site_attendance.length}
            siteName={filters.office ? data.site_attendance[0]?.name : undefined}
            sites={data.site_attendance}
            detailsAllowed={data.roster_details_allowed}
            onOpenRoster={(selection) => {
              openRoster(selection);
              rosterDetails.current?.querySelector("summary")?.focus();
            }}
          />
          <SummaryKpis data={data} zoneText={zoneText} canReview={canReview} attendanceHref={attendanceHref} />
          {!data.is_historical && roles.length > 0 && <ServicePanel query={services} service={filters.service}
            security={roles.some(r => ["super_admin","hr_admin","office_admin","bujp_admin","squad_leader","korlap"].includes(r))}
            driver={driverMonitor}
            onSelect={(office, service) => updateFilters({office, service})} />}
          {!data.is_historical && !services.isError && services.data?.some(s =>
            s.office_id === filters.office && s.service_line === filters.service
          ) && <PerformancePanel scope={scopeKey} office={filters.office} service={filters.service} />}
          {!data.is_historical && handleCases && (
            <OperationsCases scopeKey={scopeKey} officeId={filters.office}
              organizationId={filters.organization} serviceLine={filters.service} />
          )}
          {!data.is_historical && <ServiceComplaints scopeKey={scopeKey} officeId={filters.office}
            organizationId={filters.organization} serviceLine={filters.service} />}
          <div id="cakupan-shift" className="scroll-mt-20">
          <CoverageCard
            data={data}
            zone={zone}
            rosterStatus={rosterStatus}
            rosterPage={rosterPage}
            rosterOpen={rosterOpen}
            loadingRows={liveQuery.isPlaceholderData}
            rosterDetails={rosterDetails}
            onSelect={openRoster}
            setRosterPage={setRosterPage}
            setRosterOpen={setRosterOpen}
          />
          </div>
          <div id="status-lokasi" className="scroll-mt-20">
          <SiteOverview data={data} selectedId={filters.office} onSelect={selectSite}
            unavailable={liveQuery.isError || liveQuery.isPaused} service={filters.service}
            scopeKey={scopeKey} organization={filters.organization}
            showDigests={roles.some(role => ["super_admin", "hr_admin", "office_admin", "korlap", "bujp_admin", "auditor"].includes(role))}
            criticalSites={data.is_historical || accessDenied(sos.error) ? [] : sos.data?.active_office_ids ?? []} />
          </div>
          {!data.is_historical && roles.length > 0 && (
            <OperationsNotifications scopeKey={scopeKey} officeId={filters.office}
              organizationId={filters.organization} />
          )}
        </>}
        {data?.comparison && <AttendanceBySite data={data} onSelect={selectSite} />}
        {trendQuery.data?.attendance ? <AttendanceTrend days={trendQuery.data.attendance} />
          : trendQuery.isPending && <LoadingBlock label="Memuat tren kehadiran…" />}
        {queueData ? <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
            <div className={options?.summary_first === false ? "order-last" : undefined}><LeaveQueueCard data={queueData} zone={zone} /></div>
            <RecentActivityCard
              data={queueData}
              zone={zone}
              zoneText={zoneText}
              activityPage={activityPage}
              isPending={queueQuery.isPending || queueQuery.isPlaceholderData}
              isError={queueQuery.isError}
              onActivityPageChange={setActivityPage}
              onRefetch={() => void queueQuery.refetch()}
            />
          </div> : queueQuery.isPending && <LoadingBlock label="Memuat pengajuan dan aktivitas…" />}
      </>}
    </div>
  );
}
