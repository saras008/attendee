"use client";

import { Building2, CalendarDays, Clock3, MapPin, UsersRound } from "lucide-react";

import {
  AttendanceDistributionChart,
  AttendanceTrendChart,
  DepartmentDistributionChart,
  OfficePerformanceChart,
} from "@/components/dashboard/dashboard-charts";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import type { DashboardData } from "@/lib/api/types";
import { formatDate, formatNumber } from "@/lib/utils";

function ServicePortfolio({ data }: { data: DashboardData }) {
  return (
    <div className="space-y-3">
      <p className="text-xs text-muted-foreground">
        Kontrak aktif pada snapshot {formatDate(data.time_contexts.snapshot.date)}; aktivitas memakai periode terpilih.
      </p>
      {data.client_service_overview.length ? (
        <div className="grid gap-4 md:grid-cols-3">
          {data.client_service_overview.map((service) => (
            <Card key={service.service_line}>
              <CardHeader>
                <CardTitle>
                  {service.service_line === "security"
                    ? "Keamanan"
                    : service.service_line === "cleaning"
                      ? "Kebersihan"
                      : "Penyediaan tenaga kerja"}
                </CardTitle>
                <CardDescription>{formatNumber(service.active_contracts)} kontrak aktif</CardDescription>
              </CardHeader>
              <CardContent className="grid grid-cols-3 gap-3 text-sm">
                <div><p className="font-semibold">{formatNumber(service.active_clients)}</p><p className="text-xs text-muted-foreground">Klien</p></div>
                <div><p className="font-semibold">{formatNumber(service.active_offices)}</p><p className="text-xs text-muted-foreground">Lokasi</p></div>
                <div>
                  <p className="font-semibold">
                    {formatNumber(
                      service.service_line === "security"
                        ? service.patrol_scans
                        : service.service_line === "cleaning"
                          ? service.cleaning_activities
                          : service.roster_assignments,
                    )}
                  </p>
                  <p className="text-xs text-muted-foreground">Aktivitas</p>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      ) : (
        <Card>
          <CardContent className="p-6 text-sm text-muted-foreground">
            Belum ada kontrak layanan aktif dalam cakupan ini. Pilih organisasi atau lokasi lain bila diperlukan.
          </CardContent>
        </Card>
      )}
    </div>
  );
}

export function DashboardAnalytics({
  data,
  range,
  onRangeChange,
}: {
  data: DashboardData;
  range: "7" | "30" | "custom";
  onRangeChange: (value: "7" | "30" | "custom") => void;
}) {
  const canViewLocation = data.view !== "employee";
  const canViewDepartment = data.view === "super_admin" || data.view === "hr_admin" || data.view === "auditor";
  const canViewTenant = data.view === "super_admin" || data.view === "hr_admin" || data.view === "office_admin";

  return (
    <section aria-labelledby="attendance-analytics" className="space-y-3">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <h2 id="attendance-analytics" className="text-sm font-semibold uppercase tracking-wide text-muted-foreground">
            Analitik sesuai pertanyaan
          </h2>
          <p className="mt-1 text-xs text-muted-foreground">
            Rentang global {formatDate(data.time_contexts.period.date_from)}–{formatDate(data.time_contexts.period.date_to)}.
          </p>
        </div>
        <Badge variant="secondary">Kontrol periode dalam tab berlaku pada grafik lokal</Badge>
      </div>

      <Tabs defaultValue="today" className="dashboard-analytics-shell rounded-lg border bg-card p-3 sm:p-4">
        <TabsList>
          <TabsTrigger value="today"><Clock3 className="mr-1 inline size-3.5" />Hari ini</TabsTrigger>
          <TabsTrigger value="period"><CalendarDays className="mr-1 inline size-3.5" />Periode</TabsTrigger>
          {canViewLocation ? <TabsTrigger value="location"><MapPin className="mr-1 inline size-3.5" />Lokasi</TabsTrigger> : null}
          {canViewDepartment ? <TabsTrigger value="department"><UsersRound className="mr-1 inline size-3.5" />Departemen</TabsTrigger> : null}
          {canViewTenant ? <TabsTrigger value="tenant"><Building2 className="mr-1 inline size-3.5" />Tenant/klien</TabsTrigger> : null}
        </TabsList>
        <TabsContent value="today">
          <AttendanceDistributionChart data={data.attendance_distribution} />
        </TabsContent>
        <TabsContent value="period">
          <AttendanceTrendChart
            data={data.trends}
            range={range}
            onRangeChange={(value) => {
              if (value === "7" || value === "30" || value === "custom") {
                onRangeChange(value);
              }
            }}
          />
        </TabsContent>
        {canViewLocation ? (
          <TabsContent value="location">
            <OfficePerformanceChart data={data.office_performance} />
          </TabsContent>
        ) : null}
        {canViewDepartment ? (
          <TabsContent value="department">
            <DepartmentDistributionChart data={data.department_distribution} />
          </TabsContent>
        ) : null}
        {canViewTenant ? (
          <TabsContent value="tenant">
            <ServicePortfolio data={data} />
          </TabsContent>
        ) : null}
      </Tabs>
    </section>
  );
}
