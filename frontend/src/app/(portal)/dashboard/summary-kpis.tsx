"use client";

import {
  AlertTriangle, CheckCircle2, CircleCheck, ClipboardCheck, Clock3, UserCheck, Users,
} from "lucide-react";

import { MetricCard, metricTones } from "@/components/shared/metric-card";
import { Badge } from "@/components/ui/badge";
import { dateLabel } from "@/lib/timezone";

import { number, percent, type Summary } from "./model";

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
  const cards = data.is_historical && finalDay ? [
    { label: "Pemenuhan shift (final)", value: finalDay.coverage_pct == null ? undefined : percent.format(finalDay.coverage_pct / 100), icon: CheckCircle2,
      detail: `${finalDay.filled} dari ${finalDay.scheduled} shift terjadwal terisi`, tone: metricTones.green, href: undefined, linkLabel: undefined },
    { label: "Tidak hadir", value: finalDay.absent, icon: AlertTriangle, detail: "Status akhir hari, bukan kekurangan shift berjalan",
      tone: metricTones.orange, href: attendanceHref("absent"), linkLabel: "Lihat absensi tidak hadir" },
    { label: "Hadir tercatat", value: finalDay.filled, icon: UserCheck, detail: "Tepat waktu dan terlambat", tone: metricTones.green,
      href: attendanceHref("confirmed"), linkLabel: "Lihat absensi hadir tercatat" },
    { label: "Perlu tinjauan", value: finalDay.pending_review, icon: ClipboardCheck, detail: "Catatan absensi menunggu keputusan final", tone: metricTones.violet,
      href: attendanceHref("pending_review"), linkLabel: "Lihat absensi perlu tinjauan" },
    { label: "Karyawan aktif", value: kpis?.karyawan_aktif, icon: Users, detail: "Status kepegawaian saat ini", tone: metricTones.blue,
      href: "/employees", linkLabel: "Lihat karyawan aktif" },
    { label: "Terjadwal hari ini", value: finalDay.scheduled, icon: ClipboardCheck, detail: "Jumlah shift terjadwal pada tanggal ini", tone: metricTones.blue,
      href: attendanceHref(), linkLabel: "Lihat shift terjadwal" },
    { label: "Terlambat", value: todayLate, icon: Clock3, detail: "Termasuk dalam hadir tercatat", tone: metricTones.violet,
      href: attendanceHref("late"), linkLabel: "Lihat absensi terlambat" },
    { label: "Izin/sakit/cuti", value: finalDay.on_leave, icon: CircleCheck, detail: "Shift terjadwal dengan izin disetujui", tone: metricTones.orange,
      href: undefined, linkLabel: undefined },
  ] : [
    { label: "Pemenuhan shift berjalan", value: kpis?.pemenuhan_shift_berjalan == null ? undefined : percent.format(kpis.pemenuhan_shift_berjalan / 100), icon: CheckCircle2,
      detail: running?.basis === "staffing_target" ? "Dibanding kebutuhan personel yang dikonfigurasi" : "Perkiraan dari shift berjalan yang terjadwal",
      tone: metricTones.green, href: undefined, linkLabel: undefined },
    { label: "Kekurangan personel", value: kpis?.kekurangan_personel, icon: AlertTriangle,
      detail: [
        running?.pending_review ? `${running.pending_review} menunggu tinjauan, belum terisi (bukan alpa)` : "",
        running?.on_leave ? `${running.on_leave} berizin tidak mengurangi kebutuhan` : "",
      ].filter(Boolean).join(" · ") || "Kebutuhan shift berjalan yang belum terisi",
      tone: metricTones.orange, href: undefined, linkLabel: undefined },
    { label: "Hadir tercatat", value: kpis?.hadir_tercatat, icon: UserCheck, detail: "Tepat waktu dan terlambat", tone: metricTones.green,
      href: attendanceHref("confirmed"), linkLabel: "Lihat absensi hadir tercatat" },
    { label: "Belum check-in", value: kpis?.belum_check_in, icon: Clock3,
      detail: [
        "Seluruh petugas shift berjalan tanpa catatan masuk; bukan alpa",
        kpis?.belum_check_in_melewati_toleransi != null
          ? `${kpis.belum_check_in_melewati_toleransi} melewati toleransi`
          : "",
      ].filter(Boolean).join(" · "),
      tone: metricTones.violet,
      href: attendanceHref(), linkLabel: "Lihat absensi belum check-in" },
    { label: "Karyawan aktif", value: kpis?.karyawan_aktif, icon: Users, detail: "Status kepegawaian saat ini", tone: metricTones.blue,
      href: "/employees", linkLabel: "Lihat karyawan aktif" },
    { label: "Terjadwal hari ini", value: kpis?.terjadwal_hari_ini, icon: ClipboardCheck, detail: "Jumlah shift terjadwal", tone: metricTones.blue,
      href: attendanceHref(), linkLabel: "Lihat shift terjadwal" },
    { label: "Terlambat", value: kpis?.terlambat, icon: Clock3, detail: "Termasuk dalam hadir tercatat", tone: metricTones.violet,
      href: attendanceHref("late"), linkLabel: "Lihat absensi terlambat" },
    { label: "Izin/sakit/cuti", value: kpis?.izin_sakit_cuti, icon: CircleCheck, detail: "Shift terjadwal dengan izin disetujui", tone: metricTones.orange,
      href: undefined, linkLabel: undefined },
  ];

  return (
    <section aria-labelledby="summary-today" className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <h2 id="summary-today" className="text-lg font-semibold text-slate-900">
          {data.is_historical ? "Tanggal historis" : "Hari ini"} · {dateLabel(data.snapshot_date)} · {zoneText}
        </h2>
        {data.sites_with_different_local_date > 0 && <Badge variant="info">
          {number.format(data.sites_with_different_local_date)} lokasi memiliki tanggal bertugas berbeda menurut waktu setempat
        </Badge>}
      </div>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {cards.slice(0, 4).map(({ label, value, icon, detail, tone, href, linkLabel }, index) => (
          <MetricCard stacked key={label} label={label} icon={icon} detail={detail} tone={tone}
            className={index === 3 ? "hidden sm:block" : undefined}
            value={value == null ? "—" : typeof value === "number" ? number.format(value) : value}
            valueNote={label === "Hadir tercatat" && kpis?.hadir_vs_aktif != null
              ? <Badge variant="success" title="Hadir tercatat dibanding jumlah karyawan aktif">{percent.format(kpis.hadir_vs_aktif / 100)}</Badge>
              : undefined}
            href={canReview ? href : undefined} linkLabel={linkLabel} />
        ))}
      </div>
      <div className="hidden gap-4 sm:grid sm:grid-cols-2 xl:grid-cols-4">
        {cards.slice(4).map(({ label, value, icon, detail, tone, href, linkLabel }) => (
          <MetricCard stacked key={label} label={label} icon={icon} detail={detail} tone={tone}
            value={value == null ? "—" : typeof value === "number" ? number.format(value) : value}
            href={canReview ? href : undefined} linkLabel={linkLabel} />
        ))}
      </div>
    </section>
  );
}
