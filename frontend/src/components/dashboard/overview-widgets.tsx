"use client";

import type { LucideIcon } from "lucide-react";
import { ArrowRight, ArrowUpRight, Building2, CircleHelp, Clock3, FileText } from "lucide-react";
import Link from "next/link";
import { Bar, BarChart, CartesianGrid, Cell, LabelList, Legend, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { ChartTooltip } from "@/components/dashboard/dashboard-charts";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/feedback";
import type { DashboardActionItem, DashboardOfficePerformance, DashboardRecentActivity, DashboardTrendPoint } from "@/lib/api/types";
import { type DashboardFilters, withDashboardContext } from "@/lib/dashboard-context";
import { cn, formatDateTime, formatNumber, titleize } from "@/lib/utils";

const TREND_COLORS = { present: "#155EEF", late: "#F59E0B", absent: "#EF4444", on_leave: "#94A3B8" };
const DONUT_COLORS = ["#155EEF", "#15803D", "#6D28D9", "#B45309", "#0EA5E9", "#BD3F00"];

const kpiToneClass = {
  default: "bg-[#155EEF] shadow-[#155EEF]/20",
  success: "bg-[#15803D] shadow-[#15803D]/20",
  warning: "bg-[#B45309] shadow-[#B45309]/20",
  danger: "bg-[#BA1A1A] shadow-[#BA1A1A]/20",
  info: "bg-[#6D28D9] shadow-[#6D28D9]/20",
} as const;

export function OverviewKpiCard({
  label,
  value,
  icon: Icon,
  hint,
  tone = "default",
  href,
  definition,
}: {
  label: string;
  value: number | string;
  icon: LucideIcon;
  hint?: string;
  tone?: keyof typeof kpiToneClass;
  href?: string;
  definition?: string;
}) {
  const displayValue = typeof value === "number" ? formatNumber(value) : value;
  const content = (
    <Card className={cn("h-full border-slate-200 p-4 shadow-sm transition-all", href && "hover:border-[#155EEF]/40 hover:shadow-md")}>
      <div className="flex items-start gap-3">
        <span className={cn("flex size-10 shrink-0 items-center justify-center rounded-full text-white shadow-sm", kpiToneClass[tone])}>
          <Icon className="size-5" aria-hidden="true" />
        </span>
        <div className="min-w-0 space-y-0.5">
          <p className="flex items-center gap-1 text-xs text-slate-500">
            {label}
            {definition ? (
              <span className="inline-flex rounded" title={definition} aria-label={definition} tabIndex={href ? undefined : 0}>
                <CircleHelp className="size-3.5" aria-hidden="true" />
              </span>
            ) : null}
          </p>
          <p className="text-[1.75rem] font-bold leading-tight tracking-tight text-slate-900 tabular-nums">{displayValue}</p>
          {hint ? <p className={cn("text-xs", tone === "success" ? "text-[#15803D]" : tone === "warning" ? "text-[#B45309]" : tone === "danger" ? "text-[#BA1A1A]" : "text-slate-500")}>{hint}</p> : null}
        </div>
      </div>
    </Card>
  );
  if (!href) return content;
  return (
    <Link href={href} className="block rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring" aria-label={`${label}: ${displayValue}. ${hint ?? ""} Buka detail`}>
      {content}
    </Link>
  );
}

export function AttendanceTrendBars({
  data,
  range,
  onRangeChange,
}: {
  data: DashboardTrendPoint[];
  range: string;
  onRangeChange: (value: string) => void;
}) {
  return (
    <Card className="h-full">
      <CardHeader className="flex flex-row items-start justify-between gap-3">
        <div>
          <CardTitle className="flex items-center gap-2 text-base">Tren kehadiran</CardTitle>
          <CardDescription>Hadir, terlambat, tidak hadir, dan cuti per hari.</CardDescription>
        </div>
        <select
          className="h-8 shrink-0 rounded-md border bg-background px-2 text-xs"
          value={range}
          onChange={(event) => onRangeChange(event.target.value)}
          aria-label="Rentang tren"
        >
          <option value="7">7 hari terakhir</option>
          <option value="30">30 hari terakhir</option>
          <option value="custom">Rentang khusus</option>
        </select>
      </CardHeader>
      <CardContent className="h-72">
        {data.length ? (
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }} barCategoryGap="28%">
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="label" tick={{ fontSize: 11 }} />
              <YAxis allowDecimals={false} tick={{ fontSize: 11 }} width={40} />
              <Tooltip content={<ChartTooltip />} />
              <Legend />
              <Bar dataKey="present" name="Hadir" stackId="a" fill={TREND_COLORS.present}>
                <LabelList dataKey="present" position="insideTop" fill="#ffffff" fontSize={11} />
              </Bar>
              <Bar dataKey="late" name="Terlambat" stackId="a" fill={TREND_COLORS.late} />
              <Bar dataKey="absent" name="Tidak hadir" stackId="a" fill={TREND_COLORS.absent} />
              <Bar dataKey="on_leave" name="Cuti" stackId="a" fill={TREND_COLORS.on_leave} radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        ) : (
          <EmptyState kind="filtered" title="Belum ada data tren" description="Pilih rentang dengan aktivitas atau periksa cakupan organisasi dan lokasi." />
        )}
      </CardContent>
    </Card>
  );
}

export function DepartmentDonut({ data }: { data: Array<{ label: string; value: number }> }) {
  const total = data.reduce((sum, item) => sum + (item.value || 0), 0);
  return (
    <Card className="h-full">
      <CardHeader>
        <CardTitle className="text-base">Distribusi departemen</CardTitle>
        <CardDescription>Jumlah personel per departemen dalam cakupan saat ini.</CardDescription>
      </CardHeader>
      <CardContent>
        {total > 0 ? (
          <>
            <div className="relative h-52">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={data} dataKey="value" nameKey="label" innerRadius={62} outerRadius={84} paddingAngle={2} stroke="none">
                    {data.map((item, index) => <Cell key={item.label} fill={DONUT_COLORS[index % DONUT_COLORS.length]} />)}
                  </Pie>
                  <Tooltip content={<ChartTooltip />} />
                </PieChart>
              </ResponsiveContainer>
              <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
                <span className="text-2xl font-bold text-slate-900 tabular-nums">{formatNumber(total)}</span>
                <span className="text-xs text-slate-500">Total</span>
              </div>
            </div>
            <ul className="mt-3 space-y-2 text-sm">
              {data.map((item, index) => (
                <li key={item.label} className="flex items-center justify-between gap-3">
                  <span className="flex min-w-0 items-center gap-2">
                    <span className="size-2.5 shrink-0 rounded-full" style={{ backgroundColor: DONUT_COLORS[index % DONUT_COLORS.length] }} aria-hidden="true" />
                    <span className="truncate">{item.label}</span>
                  </span>
                  <span className="shrink-0 text-slate-600 tabular-nums">
                    {formatNumber(item.value)} <span className="text-xs text-slate-400">({Math.round((item.value / total) * 1000) / 10}%)</span>
                  </span>
                </li>
              ))}
            </ul>
          </>
        ) : (
          <EmptyState kind="configuration" title="Departemen belum dikonfigurasi" description="Tetapkan departemen pada personel untuk melihat distribusi tenaga kerja." />
        )}
      </CardContent>
    </Card>
  );
}

export function ApprovalsCard({ items, filters }: { items: DashboardActionItem[]; filters: DashboardFilters }) {
  const open = items.filter((item) => item.count > 0).slice(0, 4);
  return (
    <Card className="h-full">
      <CardHeader className="flex flex-row items-start justify-between gap-3">
        <div>
          <CardTitle className="text-base">Persetujuan</CardTitle>
          <CardDescription>Item terbuka paling prioritas dalam cakupan Anda.</CardDescription>
        </div>
        <Badge variant={open.some((item) => item.severity === "critical") ? "danger" : "secondary"}>{open.length} item</Badge>
      </CardHeader>
      <CardContent>
        {open.length ? (
          <ol className="space-y-3">
            {open.map((item) => (
              <li key={item.key} className="rounded-lg border border-slate-200 p-3">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="truncate font-medium">{item.title}</p>
                    <p className="mt-0.5 line-clamp-2 text-xs text-slate-500">{item.impact}</p>
                  </div>
                  <span className="shrink-0 text-lg font-bold text-slate-900 tabular-nums">{formatNumber(item.count)}</span>
                </div>
                <div className="mt-3 flex justify-end">
                  <Button asChild size="sm" variant="outline">
                    <Link href={withDashboardContext(item.href, filters)}>
                      Tinjau <ArrowRight className="size-3.5" aria-hidden="true" />
                    </Link>
                  </Button>
                </div>
              </li>
            ))}
          </ol>
        ) : (
          <EmptyState kind="no_data" title="Tidak ada item terbuka" description="Persetujuan dan temuan yang perlu ditindaklanjuti akan tampil di sini." />
        )}
      </CardContent>
    </Card>
  );
}

export function LatestActivityCard({ items }: { items: DashboardRecentActivity[] }) {
  return (
    <Card className="h-full">
      <CardHeader className="flex flex-row items-start justify-between gap-3">
        <div>
          <CardTitle className="flex items-center gap-2 text-base"><Clock3 className="size-4" aria-hidden="true" /> Aktivitas terbaru</CardTitle>
          <CardDescription>Check-in, check-out, dan kejadian kehadiran terbaru.</CardDescription>
        </div>
      </CardHeader>
      <CardContent>
        {items.length ? (
          <ul className="divide-y">
            {items.slice(0, 5).map((item, index) => (
              <li key={item.id ?? index} className="flex items-center justify-between gap-3 py-2.5 first:pt-0 last:pb-0">
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium">
                    {item.employee_name ?? "Personel tidak diketahui"} · {titleize(item.event_type.replace(/_/g, " "))}
                  </p>
                  <p className="truncate text-xs text-slate-500">{item.office_name ?? "Tanpa lokasi"}</p>
                </div>
                <span className="shrink-0 text-xs text-slate-500 tabular-nums">{formatDateTime(item.occurred_at ?? undefined)}</span>
              </li>
            ))}
          </ul>
        ) : (
          <EmptyState kind="filtered" title="Tidak ada aktivitas" description="Perluas periode atau ubah lokasi untuk melihat aktivitas kehadiran." />
        )}
      </CardContent>
    </Card>
  );
}

export function siteTotals(rows: DashboardOfficePerformance[]) {
  const expected = rows.reduce((sum, row) => sum + row.total_expected, 0);
  const attended = rows.reduce((sum, row) => sum + row.present + row.late, 0);
  const late = rows.reduce((sum, row) => sum + row.late, 0);
  return {
    expected,
    late,
    rate: expected > 0 ? Math.round((attended / expected) * 1000) / 10 : 0,
  };
}

export function SiteSummaryCard({ rows }: { rows: DashboardOfficePerformance[] }) {
  const totals = siteTotals(rows);
  return (
    <Card className="h-full">
      <CardHeader className="flex flex-row items-start justify-between gap-3">
        <div>
          <CardTitle className="flex items-center gap-2 text-base"><Building2 className="size-4" aria-hidden="true" /> Ringkasan per site</CardTitle>
          <CardDescription>Kehadiran per lokasi pada tanggal terpilih.</CardDescription>
        </div>
        <Button asChild variant="ghost" size="sm" className="shrink-0">
          <Link href="/offices">Lihat detail <ArrowUpRight className="size-3.5" aria-hidden="true" /></Link>
        </Button>
      </CardHeader>
      <CardContent>
        {rows.length ? (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b text-left text-xs text-slate-500">
                  <th scope="col" className="pb-2 font-medium">Site</th>
                  <th scope="col" className="pb-2 text-right font-medium">Karyawan</th>
                  <th scope="col" className="pb-2 text-right font-medium">Hadir</th>
                  <th scope="col" className="pb-2 text-right font-medium">Telat</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {rows.map((row) => (
                  <tr key={row.office_id}>
                    <td className="py-2.5 pr-2 font-medium">{row.office_name}</td>
                    <td className="py-2.5 text-right tabular-nums">{formatNumber(row.total_expected)}</td>
                    <td className="py-2.5 text-right">
                      <Badge variant={row.attendance_rate >= 90 ? "success" : "warning"}>{row.attendance_rate}%</Badge>
                    </td>
                    <td className="py-2.5 text-right tabular-nums">{formatNumber(row.late)}</td>
                  </tr>
                ))}
                <tr className="font-semibold">
                  <td className="py-2.5 pr-2">Total</td>
                  <td className="py-2.5 text-right tabular-nums">{formatNumber(totals.expected)}</td>
                  <td className="py-2.5 text-right">
                    <Badge variant="info">{totals.rate}%</Badge>
                  </td>
                  <td className="py-2.5 text-right tabular-nums">{formatNumber(totals.late)}</td>
                </tr>
              </tbody>
            </table>
          </div>
        ) : (
          <EmptyState kind="configuration" title="Belum ada data lokasi" description="Tambahkan lokasi atau beri penugasan personel pada lokasi dalam cakupan Anda." />
        )}
      </CardContent>
    </Card>
  );
}

export function ReportsCard({ filters }: { filters: DashboardFilters }) {
  return (
    <Card className="h-full border-slate-200 bg-white shadow-sm">
      <CardContent className="flex h-full flex-col justify-between gap-6 p-6">
        <div className="space-y-3">
          <span className="flex size-10 items-center justify-center rounded-full bg-blue-50 text-blue-700">
            <FileText className="size-5" aria-hidden="true" />
          </span>
          <p className="text-lg font-semibold leading-snug">Laporan operasional</p>
          <p className="text-sm text-slate-600">Lihat kehadiran dan cakupan shift sesuai filter Ringkasan.</p>
        </div>
        <Button asChild variant="secondary" className="w-fit">
          <Link href={withDashboardContext("/reports", filters)}>Buka laporan <ArrowRight className="size-3.5" aria-hidden="true" /></Link>
        </Button>
      </CardContent>
    </Card>
  );
}
