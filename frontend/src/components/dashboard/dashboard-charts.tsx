"use client";

import {
  Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart,
  Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/feedback";
import { Button } from "@/components/ui/button";
import Link from "next/link";
import type {
  AttendanceOverviewTrend,
  DashboardOfficePerformance,
  DashboardTrendPoint,
} from "@/lib/api/types";

const COLORS = { present: "#16a34a", late: "#f59e0b", absent: "#ef4444", on_leave: "#0ea5e9", pending: "#7c3aed" };

export function ChartTooltip({ active, payload, label }: any) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-md border bg-popover p-3 text-sm shadow-md">
      <p className="mb-1 font-medium">{label}</p>
      {payload.map((entry: any) => (
        <div key={entry.dataKey || entry.name} className="flex items-center justify-between gap-4 text-muted-foreground">
          <span className="flex items-center gap-2"><span className="size-2 rounded-full" style={{ backgroundColor: entry.color }} />{entry.name}</span>
          <span className="font-medium text-foreground">{entry.value}{typeof entry.value === "number" && entry.name?.toString().toLowerCase().includes("rate") ? "%" : ""}</span>
        </div>
      ))}
    </div>
  );
}

export function AttendanceDistributionChart({ data }: { data: Array<{ label: string; value: number; key: string }> }) {
  const total = data.reduce((s, d) => s + (d.value || 0), 0);
  return (
    <Card>
      <CardHeader>
        <CardTitle>Distribusi kehadiran</CardTitle>
        <CardDescription>Jumlah hadir, terlambat, tidak hadir, dan cuti untuk cakupan serta tanggal terpilih.</CardDescription>
      </CardHeader>
      <CardContent className="h-72">
        {total > 0 ? (
          <ResponsiveContainer width="100%" height="100%">
            <PieChart>
              <Pie data={data} dataKey="value" nameKey="label" innerRadius={58} outerRadius={90} paddingAngle={2}>
                {data.map((d) => <Cell key={d.key} fill={(COLORS as any)[d.key] ?? "#2563eb"} />)}
              </Pie>
              <Tooltip content={<ChartTooltip />} />
              <Legend />
            </PieChart>
          </ResponsiveContainer>
        ) : (
          <EmptyState
            kind="filtered"
            title="Belum ada distribusi kehadiran"
            description="Perluas periode atau pilih lokasi lain untuk mencari catatan kehadiran."
          />
        )}
      </CardContent>
    </Card>
  );
}

export function AttendanceTrendChart({ data, range, onRangeChange }: { data: DashboardTrendPoint[]; range: string; onRangeChange: (v: string) => void }) {
  return (
    <Card>
      <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <CardTitle>Tren kehadiran</CardTitle>
          <CardDescription>Pergerakan kehadiran harian selama periode terpilih.</CardDescription>
        </div>
        <label className="text-xs text-muted-foreground">
          <span className="sr-only">Rentang tren</span>
          <select className="h-9 rounded-md border bg-background px-3 text-sm" value={range} onChange={(e) => onRangeChange(e.target.value)} aria-label="Rentang tren">
            <option value="7">7 hari terakhir</option>
            <option value="30">30 hari terakhir</option>
            <option value="custom">Rentang khusus</option>
          </select>
        </label>
      </CardHeader>
      <CardContent className="h-72">
        {data.length ? (
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="label" tick={{ fontSize: 11 }} />
              <YAxis allowDecimals={false} tick={{ fontSize: 11 }} width={36} />
              <Tooltip content={<ChartTooltip />} />
              <Legend />
              <Line type="monotone" dataKey="present" name="Hadir" stroke={COLORS.present} strokeWidth={2} dot={false} />
              <Line type="monotone" dataKey="late" name="Terlambat" stroke={COLORS.late} strokeWidth={2} dot={false} />
              <Line type="monotone" dataKey="absent" name="Tidak hadir" stroke={COLORS.absent} strokeWidth={2} dot={false} />
              <Line type="monotone" dataKey="on_leave" name="Cuti" stroke={COLORS.on_leave} strokeWidth={2} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        ) : (
          <EmptyState
            kind="filtered"
            title="Belum ada data tren"
            description="Pilih rentang dengan aktivitas atau periksa cakupan organisasi dan lokasi."
            action={<Button size="sm" variant="outline" onClick={() => onRangeChange("30")}>Pakai 30 hari</Button>}
          />
        )}
      </CardContent>
    </Card>
  );
}

export function AttendanceOverviewTrendChart({ data }: { data: AttendanceOverviewTrend[] }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Tren kehadiran</CardTitle>
        <CardDescription>Catatan kehadiran yang diterima server dalam periode terpilih.</CardDescription>
      </CardHeader>
      <CardContent className="h-72">
        {data.length ? (
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="label" tick={{ fontSize: 11 }} />
              <YAxis allowDecimals={false} tick={{ fontSize: 11 }} width={36} />
              <Tooltip content={<ChartTooltip />} />
              <Legend />
              <Line type="monotone" dataKey="present" name="Hadir" stroke={COLORS.present} strokeWidth={2} dot={false} />
              <Line type="monotone" dataKey="late" name="Terlambat" stroke={COLORS.late} strokeWidth={2} dot={false} />
              <Line type="monotone" dataKey="absent" name="Tidak hadir (tercatat)" stroke={COLORS.absent} strokeWidth={2} dot={false} />
              <Line type="monotone" dataKey="pending_review" name="Perlu review" stroke={COLORS.pending} strokeWidth={2} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        ) : (
          <EmptyState kind="filtered" title="Belum ada tren kehadiran" description="Perluas periode atau ubah cakupan laporan." />
        )}
      </CardContent>
    </Card>
  );
}

export function OfficePerformanceChart({ data }: { data: DashboardOfficePerformance[] }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Kehadiran per lokasi</CardTitle>
        <CardDescription>Tingkat dan jumlah kehadiran per lokasi pada tanggal terpilih.</CardDescription>
      </CardHeader>
      <CardContent className="h-72">
        {data.length ? (
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="office_name" tick={{ fontSize: 11 }} />
              <YAxis allowDecimals={false} tick={{ fontSize: 11 }} width={36} />
              <Tooltip content={<ChartTooltip />} />
              <Legend />
              <Bar dataKey="present" name="Hadir" stackId="a" fill={COLORS.present} />
              <Bar dataKey="late" name="Terlambat" stackId="a" fill={COLORS.late} />
              <Bar dataKey="absent" name="Tidak hadir" stackId="a" fill={COLORS.absent} />
              <Bar dataKey="on_leave" name="Cuti" stackId="a" fill={COLORS.on_leave} radius={[4,4,0,0]} />
            </BarChart>
          </ResponsiveContainer>
        ) : (
          <EmptyState kind="configuration" title="Belum ada data lokasi" description="Tambahkan lokasi atau beri penugasan personel pada lokasi dalam cakupan Anda." action={<Button asChild size="sm" variant="outline"><Link href="/offices">Kelola lokasi</Link></Button>} />
        )}
      </CardContent>
    </Card>
  );
}

export function DepartmentDistributionChart({ data }: { data: Array<{ label: string; value: number }> }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Distribusi departemen</CardTitle>
        <CardDescription>Jumlah personel per departemen dalam cakupan saat ini.</CardDescription>
      </CardHeader>
      <CardContent className="h-72">
        {data.length ? (
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data} layout="vertical" margin={{ top: 8, right: 16, bottom: 0, left: 8 }}>
              <CartesianGrid strokeDasharray="3 3" horizontal={false} />
              <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11 }} />
              <YAxis type="category" dataKey="label" tick={{ fontSize: 11 }} width={110} />
              <Tooltip content={<ChartTooltip />} />
              <Bar dataKey="value" name="Karyawan" fill="#2563eb" radius={[0,4,4,0]} />
            </BarChart>
          </ResponsiveContainer>
        ) : (
          <EmptyState kind="configuration" title="Departemen belum dikonfigurasi" description="Tetapkan departemen pada personel untuk melihat distribusi tenaga kerja." action={<Button asChild size="sm" variant="outline"><Link href="/employees">Buka karyawan</Link></Button>} />
        )}
      </CardContent>
    </Card>
  );
}
