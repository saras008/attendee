"use client";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { dateLabel } from "@/lib/timezone";

import { employmentLabels, number, type Summary } from "./model";
import { SiteMap } from "./site-map";
import { siteStatusFor } from "./site-status";

export function SiteOverview({
  data,
  selectedId,
  onSelect,
}: {
  data: Summary;
  selectedId: string;
  onSelect: (siteId: string) => void;
}) {
  return (
    <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
      <Card className="min-w-0 border-slate-200 bg-white shadow-sm">
        <CardHeader>
          <CardTitle>Peta lokasi</CardTitle>
          <CardDescription>Klik titik lokasi untuk memfilter Ringkasan sesuai kewenangan Anda.</CardDescription>
        </CardHeader>
        <CardContent>
          <SiteMap sites={data.site_attendance} selectedId={selectedId} onSelect={onSelect} />
        </CardContent>
      </Card>
      <Card className="min-w-0 border-slate-200 bg-white shadow-sm">
        <CardHeader>
          <CardTitle>Pemantauan lokasi</CardTitle>
          <CardDescription>Absen masuk pada {dateLabel(data.snapshot_date)} · {data.is_historical ? "status akhir hari setempat." : "status menurut shift berjalan setempat."}</CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <ul className="space-y-2 text-sm">
            {data.site_attendance.map((site) => {
              const style = siteStatusFor(site.status);
              return <li key={site.id} className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-slate-100 px-3 py-2">
                <div className="min-w-0">
                  <button type="button" className="text-left font-medium text-blue-700 hover:underline"
                    onClick={() => onSelect(site.id)}>{site.name}</button>
                  <p className="text-xs text-muted-foreground">{site.filled}/{site.need} terisi · {site.status_label}
                    {site.local_date && site.local_date !== data.snapshot_date && ` · tanggal bertugas ${dateLabel(site.local_date)}`}</p>
                </div>
                <Badge variant={style.badge} className="gap-1">
                  <span aria-hidden="true">{style.marker}</span> {site.status_label}
                </Badge>
              </li>;
            })}
            {!data.site_attendance.length && <li className="text-sm text-muted-foreground">Belum ada lokasi dalam cakupan ini.</li>}
          </ul>
          {data.employment.length > 1 && <details className="text-xs text-muted-foreground">
            <summary className="cursor-pointer font-medium text-blue-700">Status kepegawaian</summary>
            <dl className="mt-2 divide-y">
              {data.employment.map(({ status, count }) => <div key={status} className="flex justify-between gap-3 py-1.5">
                <dt>{employmentLabels[status] ?? status}</dt><dd className="font-semibold tabular-nums">{number.format(count)}</dd>
              </div>)}
            </dl>
          </details>}
        </CardContent>
      </Card>
    </div>
  );
}
