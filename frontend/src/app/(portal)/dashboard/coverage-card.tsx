"use client";

import type { RefObject } from "react";

import { clockIn, dateLabel, zoneLabel } from "@/lib/timezone";
import { cn } from "@/lib/utils";

import {
  number, percent, rosterLabels,
  type RosterSelection, type RosterStatusKey, type Summary,
} from "./model";

const rosterDot: Partial<Record<RosterSelection, string>> = {
  running: "bg-[#60d794]",
  present: "bg-[#60d794]",
  not_checked_in: "bg-[#f0b429]",
  not_checked_in_overdue: "bg-[#ff8591]",
  absent: "bg-[#ff8591]",
};

export function CoverageCard({
  data,
  zone,
  rosterStatus,
  rosterPage,
  rosterOpen,
  loadingRows,
  rosterDetails,
  onSelect,
  setRosterPage,
  setRosterOpen,
}: {
  data: Summary;
  zone: string;
  rosterStatus: RosterSelection;
  rosterPage: number;
  rosterOpen: boolean;
  loadingRows: boolean;
  rosterDetails: RefObject<HTMLDetailsElement | null>;
  onSelect: (selection: RosterSelection) => void;
  setRosterPage: (page: number) => void;
  setRosterOpen: (open: boolean) => void;
}) {
  const label = rosterStatus === "running" ? "Shift berjalan"
    : rosterStatus === "not_checked_in_overdue" ? "Belum check-in melewati toleransi"
    : rosterLabels[rosterStatus];
  const running = data.running_shift;
  const finalDay = data.final_day;
  const coveragePct = data.is_historical ? finalDay?.coverage_pct : running?.coverage_pct;
  const stats = data.is_historical && finalDay ? [
    { label: "Terjadwal", value: finalDay.scheduled },
    { label: "Terisi", value: finalDay.filled },
    { label: "Absen", value: finalDay.absent },
  ] : running ? [
    { label: "Kebutuhan", value: running.need },
    { label: "Terisi", value: running.filled },
    { label: "Kekurangan", value: running.shortfall },
  ] : [];
  const pct = coveragePct ?? 0;
  const filledWidth = Math.max(0, Math.min(100, pct));
  const shortfallWidth = running && !data.is_historical
    ? Math.min(Math.max(0, 100 - filledWidth), running.need ? 100 * running.shortfall / running.need : 0)
    : 0;

  const chipClass = (active: boolean) => cn(
    "inline-flex h-8 items-center gap-1.5 rounded-[3px] border px-2.5 text-xs font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#98d0ff] disabled:cursor-not-allowed disabled:opacity-40",
    active
      ? "border-info-soft bg-info-soft font-semibold text-ink"
      : "border-white/15 bg-white/[0.035] text-[#cfdeef] hover:border-white/30 hover:bg-white/[0.08] hover:text-white",
  );

  return (
    <section className="min-w-0 rounded-[4px] border border-ink bg-ink text-white">
      <div className="p-5 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <h3 className="font-display text-[1.75rem] font-semibold leading-none text-white">
              {data.is_historical ? "Status akhir hari" : "Cakupan shift berjalan"} · {dateLabel(data.snapshot_date)}
            </h3>
            <p className="mt-2 text-[13px] leading-5 text-[#b1c6de]">
              {data.is_historical && finalDay
                ? `${number.format(finalDay.filled)} dari ${number.format(finalDay.scheduled)} shift terjadwal terisi · ${number.format(finalDay.absent)} tidak hadir`
                : running ? `${number.format(running.filled)} dari ${number.format(running.need)} kebutuhan shift berjalan terisi` : "Menunggu data"}
            </p>
            {running && !data.is_historical && <p className="mt-1 text-xs text-[#b1c6de]">
              BKO pengganti {running.replacement_bko ?? 0} · BKO tambahan {running.additional_bko ?? 0}
              {running.basis === "mixed" && " · Sebagian kebutuhan diperkirakan dari jadwal"}
            </p>}
          </div>
          {coveragePct != null && (
            <span className="inline-flex items-center rounded-[3px] bg-[#f0b429] px-2 py-1 text-[11px] font-bold text-ink">
              {percent.format(coveragePct / 100)} terisi
            </span>
          )}
        </div>

        {coveragePct != null && (
          <div className="mt-5 grid gap-4 sm:grid-cols-[auto_minmax(0,1fr)] sm:items-end">
            <p className="font-display text-[4.5rem] font-bold leading-[0.76] tracking-[-0.02em] text-white">
              {percent.format(coveragePct / 100)}
            </p>
            {stats.length > 0 && (
              <dl className="grid grid-cols-3 gap-px overflow-hidden rounded-[3px] bg-white/10">
                {stats.map((stat) => (
                  <div key={stat.label} className="bg-white/[0.05] px-3 py-2.5">
                    <dt className="text-[10.5px] font-medium leading-4 text-[#b1c6de]">{stat.label}</dt>
                    <dd className="mt-0.5 font-display text-[1.65rem] font-semibold leading-none text-white">{number.format(stat.value)}</dd>
                  </div>
                ))}
              </dl>
            )}
          </div>
        )}

        {!data.is_historical && running?.coverage_pct != null && (
          <div role="progressbar" aria-label="Cakupan shift berjalan" aria-valuenow={Math.round(running.coverage_pct)}
            className="relative mt-4 flex h-3 overflow-hidden rounded-[2px] bg-white/10">
            <div className="bg-[#60d794]" style={{ width: `${filledWidth}%` }} />
            <div className="bg-[#f0b429]" style={{ width: `${shortfallWidth}%` }} />
            <span aria-hidden="true" className="pointer-events-none absolute inset-y-0 left-1/4 w-px bg-ink/60" />
            <span aria-hidden="true" className="pointer-events-none absolute inset-y-0 left-1/2 w-px bg-ink/60" />
            <span aria-hidden="true" className="pointer-events-none absolute inset-y-0 left-3/4 w-px bg-ink/60" />
          </div>
        )}

        <div className="mt-5 flex flex-wrap gap-1.5" role="group" aria-label="Filter status roster">
          {!data.is_historical && (
            <button type="button" className={chipClass(rosterStatus === "running")}
              disabled={!data.roster_details_allowed} aria-pressed={rosterStatus === "running"}
              onClick={() => onSelect("running")}>
              {rosterDot.running && <span aria-hidden="true" className={cn("size-1.5 rounded-full", rosterDot.running)} />}
              Shift berjalan
            </button>
          )}
          {(Object.keys(rosterLabels) as Array<RosterStatusKey>).map((key) => (
            <button type="button" key={key} className={chipClass(rosterStatus === key)}
              disabled={!data.roster_details_allowed} aria-pressed={rosterStatus === key}
              onClick={() => onSelect(key)}>
              {rosterDot[key] && <span aria-hidden="true" className={cn("size-1.5 rounded-full", rosterDot[key])} />}
              {rosterLabels[key]} · {number.format(data.roster[key])}
            </button>
          ))}
        </div>

        <details className="mt-4 text-xs text-[#b1c6de]">
          <summary className="cursor-pointer font-medium text-[#cfdeef] hover:text-white">Cara dihitung</summary>
          <p className="mt-2 max-w-4xl leading-5">{data.is_historical
            ? "Status akhir hari dihitung dari catatan kehadiran final pada tanggal bertugas setempat; indikator shift berjalan dan peringatan aktif tidak ditampilkan."
            : "Pemenuhan adalah petugas hadir dibagi kebutuhan personel pada shift berjalan menurut waktu lokasi, termasuk shift yang mulai kemarin. Izin yang disetujui tidak mengurangi kebutuhan lokasi. Bila target kebutuhan belum dikonfigurasi, jumlah shift berjalan yang terjadwal dipakai sebagai perkiraan. Catatan berstatus perlu tinjauan belum dihitung terisi dan bukan alpa. Pemenuhan dibatasi maksimal 100%; kelebihan petugas dan jenis BKO belum dibedakan."}</p>
        </details>

        {!data.roster_details_allowed ? (
          <p id="roster-restricted" className="mt-4 rounded-[3px] border border-white/10 bg-white/[0.04] px-3 py-2.5 text-sm text-[#cfdeef]">
            Akun Anda hanya dapat melihat jumlah shift. Rincian petugas tidak tersedia.
          </p>
        ) : (
          <details aria-busy={loadingRows} id="summary-roster-list" ref={rosterDetails} open={rosterOpen}
            onToggle={(event) => setRosterOpen(event.currentTarget.open)} className="mt-4 text-sm">
            <summary className="cursor-pointer font-semibold text-[#98d0ff] hover:text-white">Lihat shift · {label}</summary>
            {loadingRows ? <p role="status" className="mt-3 text-xs text-[#b1c6de]">Memuat rincian shift…</p> : data.roster_rows.length ? (
              <div className="mt-3 max-h-72 overflow-auto rounded-[3px] border border-white/10">
                <table className="w-full text-left text-xs">
                  <thead className="sticky top-0 bg-[#204669] text-[#b1c6de]">
                    <tr>
                      <th scope="col" className="px-3 py-2 font-medium">Petugas</th>
                      <th scope="col" className="px-3 py-2 font-medium">Lokasi</th>
                      <th scope="col" className="px-3 py-2 font-medium">Shift (waktu lokasi)</th>
                      <th scope="col" className="px-3 py-2 font-medium">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/10">
                    {data.roster_rows.map((row, index) => {
                      const rowZone = row.timezone || zone;
                      const rowClock = clockIn(rowZone);
                      return (
                        <tr key={index}>
                          <th scope="row" className="px-3 py-2 font-medium text-white">{row.employee_name}</th>
                          <td className="px-3 py-2 text-[#dce8f6]">{data.sites.find((site) => site.id === row.office_id)?.name ?? "—"}</td>
                          <td className="px-3 py-2 tabular-nums text-[#dce8f6]">{rowClock.format(new Date(row.starts_at))}–{rowClock.format(new Date(row.ends_at))} {zoneLabel(rowZone)}</td>
                          <td className="px-3 py-2 text-[#dce8f6]">{rosterLabels[row.status as RosterStatusKey]}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            ) : <p className="mt-2 text-xs text-[#b1c6de]">Tidak ada shift dengan status ini.</p>}
            {!loadingRows && data.roster_pages > 1 && (
              <div className="mt-3 flex flex-wrap items-center gap-2">
                <button type="button" disabled={rosterPage <= 1} onClick={() => setRosterPage(rosterPage - 1)}
                  className="h-8 rounded-[3px] border border-white/15 px-3 text-xs font-medium text-white transition-colors hover:bg-white/10 disabled:cursor-not-allowed disabled:opacity-35">Sebelumnya</button>
                <span className="px-1 text-[11px] text-[#b1c6de]">Halaman {rosterPage} dari {data.roster_pages}</span>
                <button type="button" disabled={rosterPage >= data.roster_pages} onClick={() => setRosterPage(rosterPage + 1)}
                  className="h-8 rounded-[3px] border border-white/15 px-3 text-xs font-medium text-white transition-colors hover:bg-white/10 disabled:cursor-not-allowed disabled:opacity-35">Berikutnya</button>
              </div>
            )}
          </details>
        )}
      </div>
    </section>
  );
}
