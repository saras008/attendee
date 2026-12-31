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
    <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1.85fr)_minmax(0,1fr)]">
      <Card className="ops-panel min-w-0">
        <CardHeader>
          <CardTitle>Peta lokasi</CardTitle>
          <CardDescription>Klik titik lokasi untuk memfilter Ringkasan sesuai kewenangan Anda.</CardDescription>
        </CardHeader>
        <CardContent>
          <SiteMap sites={data.site_attendance} selectedId={selectedId} onSelect={onSelect} />
        </CardContent>
      </Card>
      <Card className="ops-panel min-w-0">
        <CardHeader>
          <CardTitle>Pemantauan lokasi</CardTitle>
          <CardDescription>Absen masuk pada {dateLabel(data.snapshot_date)} · {data.is_historical ? "status akhir hari setempat." : "status menurut shift berjalan setempat."}</CardDescription>
        </CardHeader>
        <CardContent>
          <ul className="divide-y divide-line-soft text-sm">
            {data.site_attendance.map((site) => {
              const style = siteStatusFor(site.status);
              return (
                <li key={site.id} className="flex flex-wrap items-start justify-between gap-2 py-3 first:pt-0 last:pb-0">
                  <div className="min-w-0">
                    <button type="button" className="text-left font-semibold text-ink underline-offset-4 hover:text-primary hover:underline"
                      onClick={() => onSelect(site.id)}>{site.name}</button>
                    <p className="mt-1 text-xs leading-5 text-ops-muted">{site.filled}/{site.need} terisi · {site.status_label}
                      {site.local_date && site.local_date !== data.snapshot_date && ` · tanggal bertugas ${dateLabel(site.local_date)}`}</p>
                  </div>
                  <Badge variant={style.badge} className="gap-1 rounded-[3px] px-2 py-0.5 text-[11px]">
                    <span aria-hidden="true">{style.marker}</span> {site.status_label}
                  </Badge>
                </li>
              );
            })}
            {!data.site_attendance.length && <li className="py-2 text-sm text-ops-muted">Belum ada lokasi dalam cakupan ini.</li>}
          </ul>
          {data.employment.length > 1 && (
            <details className="mt-4 border-t border-line-soft pt-3 text-xs text-ops-muted">
              <summary className="cursor-pointer font-semibold text-primary hover:underline">Status kepegawaian</summary>
              <dl className="mt-2 divide-y divide-line-soft">
                {data.employment.map(({ status, count }) => (
                  <div key={status} className="flex justify-between gap-3 py-1.5">
                    <dt>{employmentLabels[status] ?? status}</dt>
                    <dd className="font-semibold tabular-nums text-ink">{number.format(count)}</dd>
                  </div>
                ))}
              </dl>
            </details>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
