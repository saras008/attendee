"use client";

import {
  AlertTriangle, CheckCircle2, CircleCheck, ClipboardCheck, Clock3, UserCheck, Users,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";

import { Badge } from "@/components/ui/badge";
import { dateLabel } from "@/lib/timezone";
import { cn } from "@/lib/utils";

import { number, percent, type Summary } from "./model";

type KpiTone = "jade" | "amber" | "info" | "ink";

type KpiItem = {
  activeRatio?: number | null;
  label: string;
  value: number | string | null | undefined;
  icon: LucideIcon;
  detail: string;
  tone: KpiTone;
  href?: string;
  linkLabel?: string;
};

const toneIcon: Record<KpiTone, string> = {
  jade: "text-jade",
  amber: "text-[#b26a00]",
  info: "text-info-blue",
  ink: "text-ops-muted",
};

function KpiTile({
  item,
  hero = false,
  compact = false,
  canReview,
  valueNote,
}: {
  item: KpiItem;
  hero?: boolean;
  compact?: boolean;
  canReview: boolean;
  valueNote?: ReactNode;
}) {
  const Icon = item.icon;
  const display = item.value == null ? "—" : typeof item.value === "number" ? number.format(item.value) : item.value;
  const linkable = Boolean(canReview && item.href);
  const content = (
    <div
      className={cn(
        "flex h-full min-h-[6.7rem] flex-col justify-between p-3.5 sm:min-h-[7.6rem] sm:p-5",
        compact && "min-h-[5.7rem] p-3.5 sm:p-4",
        hero ? "bg-ink text-white" : compact ? "bg-paper-2" : "bg-white",
        linkable && !hero && "transition-colors hover:bg-paper-2",
      )}
    >
      <div className="flex items-start justify-between gap-3">
        <p className={cn("text-[13px] font-medium leading-5", hero ? "text-[#bad0e6]" : "text-ops-muted")}>
          {item.label}
        </p>
        <Icon aria-hidden="true" className={cn("mt-0.5 size-4 shrink-0", hero ? "text-signal-amber" : toneIcon[item.tone])} />
      </div>
      <div className="mt-3">
        <div className="flex flex-wrap items-baseline gap-2">
          <p className={cn(
            "font-display font-bold leading-[0.85] tracking-[-0.01em] tabular-nums",
            compact ? "text-[2.1rem]" : "text-[2.65rem] sm:text-[3rem]",
            hero ? "text-white" : "text-ink",
          )}>{display}</p>
          {valueNote}
        </div>
        {item.detail && (
          <p className={cn("mt-2 text-[11.5px] leading-[1.45]", hero ? "text-[#b1c6de]" : "text-ops-muted")}>
            {item.detail}
          </p>
        )}
      </div>
    </div>
  );

  if (item.href?.startsWith("#")) {
    return <a className="block h-full focus-visible:outline-2 focus-visible:outline-primary"
      href={item.href} aria-label={item.linkLabel}>{content}</a>;
  }
  if (linkable && item.href) {
    return (
      <Link href={item.href} aria-label={item.linkLabel}
        className="block h-full rounded-[2px] focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-primary">
        {content}
      </Link>
    );
  }
  return content;
}

export function SummaryKpis({
  data,
  zoneText,
  canReview,
  attendanceHref,
}: {
  data: Summary;
  zoneText: string;
  canReview: boolean;
  attendanceHref: (status?: string, site?: string) => string;
}) {
  const kpis = data.kpis;
  const running = data.running_shift;
  const finalDay = data.final_day;
  const todayLate = data.attendance.find((day) => day.date === data.snapshot_date)?.late;
  const cards: KpiItem[] = data.is_historical && finalDay ? [
    { label: "Pemenuhan shift (final)", value: finalDay.coverage_pct == null ? undefined : percent.format(finalDay.coverage_pct / 100), icon: CheckCircle2,
      detail: `${finalDay.filled} dari ${finalDay.scheduled} shift terjadwal terisi`, tone: "jade", href: undefined, linkLabel: undefined },
    { label: "Tidak hadir", value: finalDay.absent, icon: AlertTriangle, detail: "Status akhir hari, bukan kekurangan shift berjalan",
      tone: "amber", href: attendanceHref("absent"), linkLabel: "Lihat absensi tidak hadir" },
    { label: "Hadir tercatat", value: finalDay.filled, icon: UserCheck, detail: "Tepat waktu dan terlambat", tone: "jade",
      href: attendanceHref("confirmed"), linkLabel: "Lihat absensi hadir tercatat" },
    { label: "Perlu tinjauan", value: finalDay.pending_review, icon: ClipboardCheck, detail: "Catatan absensi menunggu keputusan final", tone: "info",
      href: attendanceHref("pending_review"), linkLabel: "Lihat absensi perlu tinjauan" },
    { label: "Karyawan aktif", value: kpis?.karyawan_aktif, icon: Users, detail: "Status kepegawaian saat ini", tone: "ink",
      href: "/employees", linkLabel: "Lihat karyawan aktif" },
    { label: "Terjadwal hari ini", value: finalDay.scheduled, icon: ClipboardCheck, detail: "Jumlah shift terjadwal pada tanggal ini", tone: "ink",
      href: attendanceHref(), linkLabel: "Lihat shift terjadwal" },
    { label: "Terlambat", value: todayLate, icon: Clock3, detail: "Termasuk dalam hadir tercatat", tone: "info",
      href: attendanceHref("late"), linkLabel: "Lihat absensi terlambat" },
    { label: "Izin/sakit/cuti", value: finalDay.on_leave, icon: CircleCheck, detail: "Shift terjadwal dengan izin disetujui", tone: "amber",
      href: undefined, linkLabel: undefined },
  ] : [
    { label: "Pemenuhan shift berjalan", value: kpis?.pemenuhan_shift_berjalan == null ? undefined : percent.format(kpis.pemenuhan_shift_berjalan / 100), icon: CheckCircle2,
      detail: running?.basis === "staffing_target" ? "Dibanding kebutuhan personel yang dikonfigurasi"
        : running?.basis === "mixed" ? "Target dan perkiraan untuk shift tanpa target" : "Perkiraan dari shift berjalan yang terjadwal",
      tone: "jade", href: "#cakupan-shift", linkLabel: "Lihat cakupan shift berjalan" },
    { label: "Kekurangan personel", value: kpis?.kekurangan_personel, icon: AlertTriangle,
      detail: [
        running?.pending_review ? `${running.pending_review} menunggu tinjauan, belum terisi (bukan alpa)` : "",
        running?.on_leave ? `${running.on_leave} berizin tidak mengurangi kebutuhan` : "",
      ].filter(Boolean).join(" · ") || "Kebutuhan shift berjalan yang belum terisi",
      tone: "amber", href: "#status-lokasi", linkLabel: "Lihat kekurangan per lokasi" },
    { label: "Hadir tercatat", value: kpis?.hadir_tercatat, activeRatio: kpis?.hadir_vs_aktif, icon: UserCheck, detail: "Tepat waktu dan terlambat", tone: "jade",
      href: attendanceHref("confirmed"), linkLabel: "Lihat absensi hadir tercatat" },
    { label: "Belum check-in", value: kpis?.belum_check_in, icon: Clock3,
      detail: [
        "Seluruh petugas shift berjalan tanpa catatan masuk; bukan alpa",
        kpis?.belum_check_in_melewati_toleransi != null
          ? `${kpis.belum_check_in_melewati_toleransi} melewati toleransi`
          : "",
      ].filter(Boolean).join(" · "),
      tone: "info",
      href: attendanceHref(), linkLabel: "Lihat absensi belum check-in" },
    { label: "Karyawan aktif", value: kpis?.karyawan_aktif, icon: Users, detail: "Status kepegawaian saat ini", tone: "ink",
      href: "/employees", linkLabel: "Lihat karyawan aktif" },
    { label: "Terjadwal hari ini", value: kpis?.terjadwal_hari_ini, icon: ClipboardCheck, detail: "Jumlah shift terjadwal", tone: "ink",
      href: attendanceHref(), linkLabel: "Lihat shift terjadwal" },
    { label: "Terlambat", value: kpis?.terlambat, icon: Clock3, detail: "Termasuk dalam hadir tercatat", tone: "info",
      href: attendanceHref("late"), linkLabel: "Lihat absensi terlambat" },
    { label: "Izin/sakit/cuti", value: kpis?.izin_sakit_cuti, icon: CircleCheck, detail: "Shift terjadwal dengan izin disetujui", tone: "amber",
      href: undefined, linkLabel: undefined },
  ];

  return (
    <section aria-labelledby="summary-today" className="space-y-2.5 sm:space-y-3">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <h2 id="summary-today" className="font-display text-[1.5rem] font-semibold leading-none text-ink sm:text-[1.7rem]">
          {data.is_historical ? "Tanggal historis" : "Hari ini"} · {dateLabel(data.snapshot_date)} · {zoneText}
        </h2>
        {data.sites_with_different_local_date > 0 && (
          <span className="inline-flex items-center gap-1.5 rounded-[3px] border border-[#e7c979] bg-amber-soft px-2 py-1 text-[11px] font-medium text-[#6b4700]">
            <AlertTriangle aria-hidden="true" className="size-3.5" />
            {number.format(data.sites_with_different_local_date)} lokasi memiliki tanggal bertugas berbeda menurut waktu setempat
          </span>
        )}
      </div>
      <div className="ops-kpi-band group">
        <div className="grid grid-cols-1 gap-px bg-line sm:grid-cols-2 xl:grid-cols-4">
          {cards.slice(0, 4).map((item, index) => (
            <div key={item.label} className={cn("min-w-0", index === 3 && "hidden group-has-[details[open]]:block sm:block")}>
              <KpiTile item={item} hero={index === 0} canReview={canReview}
                valueNote={item.activeRatio != null
                  ? <Badge variant="success" title="Hadir tercatat dibanding jumlah karyawan aktif"
                      className="rounded-[3px] bg-jade-soft px-1.5 py-0.5 text-[11px] font-semibold text-[#0b5a4a] hover:bg-jade-soft">
                      {percent.format(item.activeRatio / 100)}
                    </Badge>
                  : undefined} />
            </div>
          ))}
        </div>
        <details className="border-t border-line bg-white">
          <summary className="cursor-pointer px-4 py-3 text-sm font-medium">Lihat indikator pendukung</summary>
          <div className="grid gap-px bg-line sm:grid-cols-2 xl:grid-cols-4">
          {cards.slice(4).map((item) => (
            <div key={item.label} className="min-w-0">
              <KpiTile item={item} compact canReview={canReview} />
            </div>
          ))}
        </div>
        </details>
      </div>
    </section>
  );
}
