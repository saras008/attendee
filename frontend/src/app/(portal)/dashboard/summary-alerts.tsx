"use client";

import {
  AlertTriangle, ArrowRight, BellRing, ClipboardCheck, Clock3, Info, MapPin,
} from "lucide-react";
import Link from "next/link";

import { Badge, type BadgeProps } from "@/components/ui/badge";

import { number, type SummaryAlert } from "./model";

const severityLabels: Record<SummaryAlert["severity"], string> = {
  kritis: "Kritis", tinggi: "Tinggi", sedang: "Sedang", informasi: "Informasi",
};
const severityBadges: Record<SummaryAlert["severity"], { badge: BadgeProps["variant"]; icon: typeof BellRing }> = {
  kritis: { badge: "danger", icon: AlertTriangle },
  tinggi: { badge: "warning", icon: Clock3 },
  sedang: { badge: "info", icon: ClipboardCheck },
  informasi: { badge: "secondary", icon: Info },
};

export function SummaryAlerts({
  alerts,
  isHistorical,
  visibleSiteCount,
  siteName,
  onOpenRoster,
}: {
  alerts: SummaryAlert[];
  isHistorical: boolean;
  visibleSiteCount: number;
  siteName?: string;
  onOpenRoster: (alert: SummaryAlert) => void;
}) {
  return (
    <section aria-labelledby="summary-alerts" className="space-y-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="summary-alerts" className="text-lg font-semibold text-slate-900">Peringatan</h2>
        <Badge variant="default" className="gap-1.5"><MapPin aria-hidden="true" className="size-3.5" />
          {visibleSiteCount === 0 ? "Tidak ada lokasi dalam cakupan" : `${number.format(visibleSiteCount)} lokasi dalam cakupan Ringkasan`}
          {siteName ? ` · ${siteName}` : ""}
        </Badge>
      </div>
      {isHistorical ? <div className="rounded-lg border border-slate-200 bg-slate-50 px-4 py-3 text-sm text-slate-700">
        Tanggal historis · peringatan aktif disembunyikan dan diganti status akhir hari.
      </div> : alerts.length ? <ul aria-label="Peringatan Ringkasan" className="space-y-2">
        {alerts.map((alert) => {
          const style = severityBadges[alert.severity];
          const Icon = style.icon;
          return <li key={alert.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-white px-4 py-3 shadow-xs">
            <div className="flex min-w-0 items-start gap-3">
              <Icon aria-hidden="true" className="mt-0.5 size-5 shrink-0 text-slate-700" />
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant={style.badge}>{severityLabels[alert.severity]}</Badge>
                  <span className="font-semibold text-slate-900">{alert.title}</span>
                </div>
                {alert.detail && <p className="mt-0.5 text-xs text-muted-foreground">{alert.detail}</p>}
              </div>
            </div>
            {alert.target === "roster" ? (
              <button type="button" aria-controls="summary-roster-list"
                className="inline-flex items-center gap-1 font-medium text-blue-700 hover:underline"
                onClick={() => onOpenRoster(alert)}>Lihat rincian <ArrowRight aria-hidden="true" className="size-4" /></button>
            ) : alert.href ? (
              <Link className="inline-flex items-center gap-1 font-medium text-blue-700 hover:underline" href={alert.href}>
                Lihat rincian <ArrowRight aria-hidden="true" className="size-4" />
              </Link>
            ) : null}
          </li>;
        })}
      </ul> : <div className="flex items-center gap-2 rounded-lg border border-emerald-100 bg-emerald-50 px-4 py-3 text-sm text-emerald-900">
        <BellRing aria-hidden="true" className="size-4" /> Tidak ada peringatan aktif.
      </div>}
    </section>
  );
}
