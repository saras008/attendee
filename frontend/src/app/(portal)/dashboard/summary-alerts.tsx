"use client";

import {
  AlertTriangle, BellRing, ClipboardCheck, Clock3, Info, MapPin,
} from "lucide-react";
import Link from "next/link";

import { Badge, type BadgeProps } from "@/components/ui/badge";
import { SERVICE_LINE_LABELS } from "@/lib/operational-copy";
import { cn } from "@/lib/utils";

import { number, type RosterSelection, type SiteAttendance, type SummaryAlert } from "./model";

const severityLabels: Record<SummaryAlert["severity"], string> = {
  kritis: "Kritis", tinggi: "Tinggi", sedang: "Sedang", informasi: "Informasi",
};

const severityStyles: Record<SummaryAlert["severity"], {
  badge: BadgeProps["variant"];
  icon: typeof BellRing;
  strip: string;
  iconColor: string;
  badgeClass: string;
}> = {
  kritis: {
    badge: "danger", icon: AlertTriangle, strip: "bg-brick", iconColor: "text-brick",
    badgeClass: "rounded-[3px] bg-brick px-1.5 py-0.5 text-[11px] font-semibold text-white hover:bg-brick",
  },
  tinggi: {
    badge: "warning", icon: Clock3, strip: "bg-signal-amber", iconColor: "text-[#b26a00]",
    badgeClass: "rounded-[3px] bg-amber-soft px-1.5 py-0.5 text-[11px] font-semibold text-[#6b4700] hover:bg-amber-soft",
  },
  sedang: {
    badge: "info", icon: ClipboardCheck, strip: "bg-info-blue", iconColor: "text-info-blue",
    badgeClass: "rounded-[3px] bg-info-soft px-1.5 py-0.5 text-[11px] font-semibold text-[#17487d] hover:bg-info-soft",
  },
  informasi: {
    badge: "secondary", icon: Info, strip: "bg-[#8498ae]", iconColor: "text-ops-muted",
    badgeClass: "rounded-[3px] bg-[#eaf0f6] px-1.5 py-0.5 text-[11px] font-semibold text-ops-muted hover:bg-[#eaf0f6]",
  },
};

function alertAge(since: string, generatedAt: string) {
  const minutes = Math.max(0, Math.floor((Date.parse(generatedAt) - Date.parse(since)) / 60000));
  if (minutes < 60) return `${minutes} menit`;
  if (minutes < 1440) return `${Math.floor(minutes / 60)} jam`;
  return `${Math.floor(minutes / 1440)} hari`;
}

export function SummaryAlerts({
  generatedAt,
  alerts,
  isHistorical,
  visibleSiteCount,
  siteName,
  sites,
  detailsAllowed,
  onOpenRoster,
}: {
  generatedAt: string;
  alerts: SummaryAlert[];
  isHistorical: boolean;
  visibleSiteCount: number;
  siteName?: string;
  sites: SiteAttendance[];
  detailsAllowed: boolean;
  onOpenRoster: (selection: RosterSelection) => void;
}) {
  return (
    <section aria-labelledby="summary-alerts" className="space-y-2.5 sm:space-y-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="summary-alerts" className="font-display text-[1.55rem] font-semibold leading-none text-ink sm:text-[1.7rem]">Peringatan</h2>
        <span className="inline-flex items-center gap-1.5 text-xs text-ops-muted">
          <MapPin aria-hidden="true" className="size-3.5 shrink-0" />
          {visibleSiteCount === 0 ? "Tidak ada lokasi dalam cakupan" : `${number.format(visibleSiteCount)} lokasi dalam cakupan Ringkasan`}
          {siteName ? ` · ${siteName}` : ""}
        </span>
      </div>
      {isHistorical ? (
        <div className="rounded-[4px] border border-line bg-paper-2 px-4 py-3 text-sm text-ops-muted">
          Tanggal historis · peringatan aktif disembunyikan dan diganti status akhir hari.
        </div>
      ) : alerts.length ? (
        <ul aria-label="Peringatan Ringkasan" className="divide-y divide-line-soft overflow-hidden rounded-[4px] border border-line bg-white">
          {alerts.map((alert) => {
            const style = severityStyles[alert.severity];
            const Icon = style.icon;
            const site = alert.target === "shortfall" && sites.find((item) => item.id === alert.office_id);
            const selection = alert.roster_status;
            return (
              <li key={alert.id} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1.5 px-3 py-2.5 sm:px-4 sm:py-3">
                <div className="flex min-w-0 items-start gap-3">
                  <span aria-hidden="true" className={cn("mt-0.5 h-9 w-[3px] shrink-0 rounded-full sm:h-10", style.strip)} />
                  <Icon aria-hidden="true" className={cn("mt-0.5 size-[18px] shrink-0", style.iconColor)} />
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge variant={style.badge} className={style.badgeClass}>{severityLabels[alert.severity]}</Badge>
                      <span className="text-[15px] font-semibold leading-snug text-ink">{alert.title}</span>
                    </div>
                    {alert.oldest_at && <p className="text-xs text-ops-muted">Tertua · {alertAge(alert.oldest_at, generatedAt)}</p>}
                    {alert.detail && <p className="mt-0.5 text-xs leading-5 text-ops-muted">{alert.detail}</p>}
                  </div>
                </div>
                {site ? (
                  <details className="basis-full pl-0 text-xs sm:basis-auto sm:pl-0 sm:text-right">
                    <summary className="cursor-pointer font-semibold text-primary hover:underline">Lihat rincian kebutuhan</summary>
                    <div className="mt-2 space-y-1 rounded-[3px] border border-line-soft bg-paper-2 p-3 text-left text-ops-muted sm:min-w-64">
                      <p className="font-medium text-ink">{site.name} · Kebutuhan {site.need} · Terisi {site.filled} · Kekurangan {site.shortfall}</p>
                      {Object.entries(alert.shortfall_by_service ?? {}).map(([line, count]) => (
                        <p key={line}>{SERVICE_LINE_LABELS[line] ?? line} · {count} belum terisi</p>
                      ))}
                      <p>{site.basis === "staffing_target" ? "Berdasarkan target kebutuhan personel" : "Perkiraan dari shift berjalan"}</p>
                    </div>
                  </details>
                ) : alert.target === "roster" && selection ? (
                  <button type="button" disabled={!detailsAllowed}
                    aria-controls={detailsAllowed ? "summary-roster-list" : undefined}
                    aria-describedby={detailsAllowed ? undefined : "roster-restricted"}
                    className="shrink-0 rounded-[3px] text-xs font-semibold text-primary underline-offset-4 hover:underline disabled:cursor-not-allowed disabled:text-ops-muted disabled:no-underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
                    onClick={() => onOpenRoster(selection)}>Lihat rincian</button>
                ) : alert.href ? (
                  <Link className="shrink-0 rounded-[3px] text-xs font-semibold text-primary underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary" href={alert.href}>
                    Lihat rincian
                  </Link>
                ) : null}
              </li>
            );
          })}
        </ul>
      ) : (
        <div className="flex items-center gap-2 rounded-[4px] border border-[#c7ddd4] bg-jade-soft px-4 py-3 text-sm text-[#145443]">
          <BellRing aria-hidden="true" className="size-4 shrink-0" /> Tidak ada peringatan aktif.
        </div>
      )}
    </section>
  );
}
