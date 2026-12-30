"use client";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { dateLabel } from "@/lib/timezone";

import { number, percentagePoints, rateLabel, statuses, type Summary } from "./model";
import { siteStatusFor } from "./site-status";

export function AttendanceBySite({
  data,
  onSelect,
}: {
  data: Summary;
  onSelect: (siteId: string) => void;
}) {
  return (
    <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
      <Card className="min-w-0 border-slate-200 bg-white shadow-sm">
        <CardHeader>
          <CardTitle>Kehadiran per lokasi</CardTitle>
          <CardDescription>Absen masuk pada {dateLabel(data.snapshot_date)}. Perbandingan mengikuti periode tren.</CardDescription>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          {data.site_attendance.length ? (
            <Table className="min-w-[36rem]" containerClassName="rounded-md border border-slate-200">
              <TableHeader className="bg-slate-50">
                <TableRow className="hover:bg-slate-50">
                  <TableHead scope="col">Lokasi</TableHead>
                  <TableHead scope="col">Status</TableHead>
                  {statuses.map(({ key, label }) => <TableHead key={key} scope="col" className="text-right">{label}</TableHead>)}
                  <TableHead scope="col" className="text-right">Periode ini</TableHead>
                  <TableHead scope="col" className="text-right">Sebelumnya</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data.site_attendance.map((site) => {
                  const style = siteStatusFor(site.status);
                  return <TableRow key={site.id} className="border-slate-100 hover:bg-slate-50">
                    <th scope="row" className="px-4 py-3 text-left font-medium">
                      <button type="button" className="text-left text-blue-700 hover:underline" onClick={() => {
                        onSelect(site.id);
                      }}>{site.name}</button>
                      {site.scheduled_today === 0 && <span className="block text-xs font-normal text-muted-foreground">Tanpa shift terjadwal hari ini</span>}
                    </th>
                    <TableCell><Badge variant={style.badge} className="gap-1"><span aria-hidden="true">{style.marker}</span> {site.status_label}</Badge></TableCell>
                    {statuses.map(({ key }) => <TableCell key={key} className="text-right tabular-nums">{number.format(site[key])}</TableCell>)}
                    <TableCell className="text-right text-xs tabular-nums">{rateLabel(site.comparison.current.rate)}</TableCell>
                    <TableCell className="text-right text-xs tabular-nums">{rateLabel(site.comparison.previous.rate)}</TableCell>
                  </TableRow>;
                })}
              </TableBody>
            </Table>
          ) : <p className="text-sm text-muted-foreground">Belum ada lokasi dalam cakupan ini.</p>}
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Perbandingan cakupan shift</CardTitle>
          <CardDescription>{data.has_unfinished_shifts
            ? "Periode berjalan masih mencakup shift hari ini yang belum selesai."
            : "Bandingkan dua periode dengan jumlah hari yang sama."}</CardDescription>
        </CardHeader>
        <CardContent className="grid gap-3 text-sm sm:grid-cols-2">
          <div className="flex min-h-36 flex-col justify-between gap-3 rounded-md bg-indigo-100 p-3 text-indigo-950">
            <p className="text-xs font-medium">{dateLabel(data.period_start)}–{dateLabel(data.snapshot_date)} · Berjalan</p>
            <div className="space-y-1">
              <p className="text-lg font-semibold tabular-nums">{rateLabel(data.comparison.current.rate)}</p>
              {data.comparison.delta_points != null && <Badge variant={data.comparison.delta_points > 0 ? "success" : data.comparison.delta_points < 0 ? "danger" : "secondary"}>
                {percentagePoints.format(data.comparison.delta_points)} poin persentase
              </Badge>}
            </div>
          </div>
          <div className="flex min-h-36 flex-col justify-between gap-3 rounded-md bg-slate-100 p-3">
            <p className="text-xs font-medium text-slate-600">{dateLabel(data.previous_start)}–{dateLabel(new Date(Date.parse(data.period_start) - 86400000).toISOString().slice(0, 10))} · Sebelumnya</p>
            <p className="text-lg font-semibold tabular-nums">{rateLabel(data.comparison.previous.rate)}</p>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
