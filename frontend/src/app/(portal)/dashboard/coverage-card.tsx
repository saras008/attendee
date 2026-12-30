"use client";

import type { Dispatch, RefObject, SetStateAction } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { clockIn, dateLabel, zoneLabel } from "@/lib/timezone";
import { cn } from "@/lib/utils";

import {
  number, percent, rosterBadge, rosterLabels,
  type RosterStatusKey, type Summary,
} from "./model";

export function CoverageCard({
  data,
  zone,
  rosterStatus,
  rosterPage,
  rosterOpen,
  rosterRows,
  rosterDetails,
  setRosterStatus,
  setRosterPage,
  setRosterOpen,
}: {
  data: Summary;
  zone: string;
  rosterStatus: RosterStatusKey;
  rosterPage: number | null;
  rosterOpen: boolean;
  rosterRows: Summary["roster_rows"];
  rosterDetails: RefObject<HTMLDetailsElement | null>;
  setRosterStatus: Dispatch<SetStateAction<RosterStatusKey>>;
  setRosterPage: Dispatch<SetStateAction<number | null>>;
  setRosterOpen: Dispatch<SetStateAction<boolean>>;
}) {
  const running = data.running_shift;
  const finalDay = data.final_day;
  return (
    <Card className="min-w-0 border-slate-200 bg-white shadow-sm">
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <CardTitle>{data.is_historical ? "Status akhir hari" : "Cakupan shift berjalan"} · {dateLabel(data.snapshot_date)}</CardTitle>
          {!data.is_historical && running?.coverage_pct != null && <Badge>{percent.format(running.coverage_pct / 100)} terisi</Badge>}
          {data.is_historical && finalDay?.coverage_pct != null && <Badge>{percent.format(finalDay.coverage_pct / 100)} terisi</Badge>}
        </div>
        <CardDescription>{data.is_historical && finalDay
          ? `${number.format(finalDay.filled)} dari ${number.format(finalDay.scheduled)} shift terjadwal terisi · ${number.format(finalDay.absent)} tidak hadir`
          : running ? `${number.format(running.filled)} dari ${number.format(running.need)} kebutuhan shift berjalan terisi` : "Menunggu data"}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {!data.is_historical && running?.coverage_pct != null && (() => {
          const pct = running.coverage_pct as number;
          return <div role="progressbar" aria-label="Cakupan shift berjalan" aria-valuenow={Math.round(pct)}
            className="flex h-2 overflow-hidden rounded-full bg-slate-100">
            <div className="bg-emerald-700" style={{ width: `${pct}%` }} />
            <div className="bg-rose-200" style={{ width: `${Math.min(100 - pct, running.need ? 100 * running.shortfall / running.need : 0)}%` }} />
          </div>;
        })()}
        <div className="flex flex-wrap gap-2" role="group" aria-label="Filter status roster">
          {(Object.keys(rosterLabels) as Array<RosterStatusKey>).map((key) => (
            <Button type="button" size="sm" className={cn("h-7 rounded-full px-2.5 text-xs shadow-none", rosterStatus !== key && (
              rosterBadge[key] === "success" ? "border-emerald-100 bg-emerald-50 text-emerald-800"
                : rosterBadge[key] === "warning" ? "border-amber-100 bg-amber-50 text-amber-900"
                  : rosterBadge[key] === "danger" ? "border-rose-100 bg-rose-50 text-rose-800" : "bg-slate-50"
            ))} variant={rosterStatus === key ? "default" : "outline"} key={key}
                aria-pressed={rosterStatus === key} onClick={() => {
                  setRosterStatus(key);
                  setRosterPage(null);
                  setRosterOpen(true);
                }}>
                {rosterLabels[key]} · {number.format(data.roster[key])}
              </Button>
            ))}
          </div>
        <details className="text-xs text-muted-foreground">
          <summary className="cursor-pointer font-medium">Cara dihitung</summary>
          <p className="mt-2">{data.is_historical
            ? "Status akhir hari dihitung dari catatan kehadiran final pada tanggal bertugas setempat; indikator shift berjalan dan peringatan aktif tidak ditampilkan."
            : "Pemenuhan adalah petugas hadir dibagi kebutuhan personel pada shift berjalan menurut waktu lokasi, termasuk shift yang mulai kemarin. Izin yang disetujui tidak mengurangi kebutuhan lokasi. Bila target kebutuhan belum dikonfigurasi, jumlah shift berjalan yang terjadwal dipakai sebagai perkiraan. Catatan berstatus perlu tinjauan belum dihitung terisi dan bukan alpa. Pemenuhan dibatasi maksimal 100%; kelebihan petugas dan jenis BKO belum dibedakan."}</p>
        </details>
        <details id="summary-roster-list" ref={rosterDetails} open={rosterOpen}
          onToggle={(event) => setRosterOpen(event.currentTarget.open)} className="text-sm">
          <summary className="cursor-pointer font-medium text-blue-700">Lihat shift · {rosterLabels[rosterStatus]}</summary>
          {rosterRows.length ? <div className="mt-3 max-h-72 overflow-auto">
            <table className="w-full text-left">
              <thead><tr className="border-b"><th scope="col" className="py-2">Petugas</th><th scope="col">Lokasi</th><th scope="col">Shift (waktu lokasi)</th><th scope="col">Status</th></tr></thead>
              <tbody className="divide-y">{rosterRows.map((row, index) => {
                const rowZone = row.timezone || zone;
                const rowClock = clockIn(rowZone);
                return <tr key={index}>
                  <th scope="row" className="py-2 pr-2 font-normal">{row.employee_name}</th>
                  <td className="pr-2">{data.sites.find((site) => site.id === row.office_id)?.name ?? "—"}</td>
                  <td className="pr-2">{rowClock.format(new Date(row.starts_at))}–{rowClock.format(new Date(row.ends_at))} {zoneLabel(rowZone)}</td>
                  <td>{rosterLabels[row.status as RosterStatusKey]}</td>
                </tr>;
              })}</tbody>
            </table>
          </div> : <p className="mt-2 text-muted-foreground">Tidak ada shift dengan status ini.</p>}
          {data.roster_pages > 1 && <div className="mt-3 flex flex-wrap items-center gap-2">
            <Button size="sm" variant="outline" disabled={(rosterPage ?? 1) <= 1}
              onClick={() => setRosterPage((rosterPage ?? 1) - 1)}>Sebelumnya</Button>
            <span className="text-xs text-muted-foreground">Halaman {rosterPage ?? 1} dari {data.roster_pages}</span>
            <Button size="sm" variant="outline" disabled={(rosterPage ?? 1) >= data.roster_pages}
              onClick={() => setRosterPage((rosterPage ?? 1) + 1)}>Berikutnya</Button>
          </div>}
        </details>
      </CardContent>
    </Card>
  );
}
