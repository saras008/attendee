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
  if (!data.comparison) return null;
  return (
    <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1.85fr)_minmax(0,1fr)]">
      <Card className="ops-panel min-w-0">
        <CardHeader>
          <CardTitle>Kehadiran per lokasi</CardTitle>
          <CardDescription>Absen masuk pada {dateLabel(data.snapshot_date)}. Perbandingan mengikuti periode tren.</CardDescription>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          {data.site_attendance.length ? (
            <Table className="min-w-[36rem]" containerClassName="overflow-hidden rounded-[3px] border border-line">
              <TableHeader className="bg-paper-2">
                <TableRow className="border-line hover:bg-paper-2">
                  <TableHead scope="col" className="h-10 px-4 text-[11px] font-semibold normal-case tracking-normal text-ops-muted">Lokasi</TableHead>
                  <TableHead scope="col" className="h-10 px-4 text-[11px] font-semibold normal-case tracking-normal text-ops-muted">Status</TableHead>
                  {statuses.map(({ key, label }) => <TableHead key={key} scope="col" className="h-10 px-4 text-right text-[11px] font-semibold normal-case tracking-normal text-ops-muted">{label}</TableHead>)}
                  <TableHead scope="col" className="h-10 px-4 text-right text-[11px] font-semibold normal-case tracking-normal text-ops-muted">Periode ini</TableHead>
                  <TableHead scope="col" className="h-10 px-4 text-right text-[11px] font-semibold normal-case tracking-normal text-ops-muted">Sebelumnya</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data.site_attendance.map((site) => {
                  const style = siteStatusFor(site.status);
                  return (
                    <TableRow key={site.id} className="border-line-soft hover:bg-paper-2">
                      <th scope="row" className="px-4 py-3 text-left font-medium">
                        <button type="button" className="text-left font-semibold text-ink underline-offset-4 hover:text-primary hover:underline" onClick={() => {
                          onSelect(site.id);
                        }}>{site.name}</button>
                        {site.scheduled_today === 0 && <span className="mt-0.5 block text-[11px] font-normal text-ops-muted">Tanpa shift terjadwal hari ini</span>}
                      </th>
                      <TableCell className="px-4 py-3">
                        <Badge variant={style.badge} className="gap-1 rounded-[3px] px-2 py-0.5 text-[11px]">
                          <span aria-hidden="true">{style.marker}</span> {site.status_label}
                        </Badge>
                      </TableCell>
                      {statuses.map(({ key }) => <TableCell key={key} className="px-4 py-3 text-right tabular-nums text-ink">{number.format(site[key])}</TableCell>)}
                      <TableCell className="px-4 py-3 text-right text-xs tabular-nums font-semibold text-ink">{rateLabel(site.comparison.current.rate)}</TableCell>
                      <TableCell className="px-4 py-3 text-right text-xs tabular-nums text-ops-muted">{rateLabel(site.comparison.previous.rate)}</TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          ) : <p className="text-sm text-ops-muted">Belum ada lokasi dalam cakupan ini.</p>}
        </CardContent>
      </Card>
      <Card className="ops-panel">
        <CardHeader>
          <CardTitle>Perbandingan cakupan shift</CardTitle>
          <CardDescription>{data.has_unfinished_shifts
            ? "Periode berjalan masih mencakup shift hari ini yang belum selesai."
            : "Bandingkan dua periode dengan jumlah hari yang sama."}</CardDescription>
        </CardHeader>
        <CardContent className="grid gap-3 text-sm sm:grid-cols-2 xl:grid-cols-1 2xl:grid-cols-2">
          <div className="flex min-h-36 flex-col justify-between gap-3 rounded-[3px] bg-ink p-4 text-white">
            <p className="text-[11px] font-medium leading-4 text-[#b1c6de]">{dateLabel(data.period_start)}–{dateLabel(data.snapshot_date)} · Berjalan</p>
            <div className="space-y-1.5">
              <p className="font-display text-[2.35rem] font-semibold leading-none tabular-nums">{rateLabel(data.comparison.current.rate)}</p>
              {data.comparison.delta_points != null && (
                <Badge variant={data.comparison.delta_points > 0 ? "success" : data.comparison.delta_points < 0 ? "danger" : "secondary"}
                  className="rounded-[3px] px-2 py-0.5 text-[11px] font-semibold">
                  {percentagePoints.format(data.comparison.delta_points)} poin persentase
                </Badge>
              )}
            </div>
          </div>
          <div className="flex min-h-36 flex-col justify-between gap-3 rounded-[3px] border border-line bg-paper-2 p-4">
            <p className="text-[11px] font-medium leading-4 text-ops-muted">{dateLabel(data.previous_start)}–{dateLabel(new Date(Date.parse(data.period_start) - 86400000).toISOString().slice(0, 10))} · Sebelumnya</p>
            <p className="font-display text-[2.35rem] font-semibold leading-none tabular-nums text-ink">{rateLabel(data.comparison.previous.rate)}</p>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
