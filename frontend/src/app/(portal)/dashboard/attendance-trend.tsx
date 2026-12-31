"use client";

import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { dateLabel } from "@/lib/timezone";
import { cn } from "@/lib/utils";

import { number, statuses, type AttendanceDay } from "./model";

export function AttendanceTrend({ days }: { days: AttendanceDay[] }) {
  const [selectedDate, setSelectedDate] = useState("");
  const total = (day: AttendanceDay) => day.present + day.late + day.pending_review;
  const step = Math.max(1, Math.ceil(Math.max(0, ...days.map(total)) / 4));
  const max = step * 4;
  const today = days.at(-1);
  const selected = days.find((day) => day.date === selectedDate) ?? today;
  const dayLabel = (day: AttendanceDay) => {
    if (total(day)) return statuses.map(({ key, label }) => `${label} ${number.format(day[key])}`).join(" · ");
    return day.scheduled ? "0 absensi tercatat" : "Tidak ada shift terjadwal";
  };
  return (
    <Card className="ops-panel">
      <CardHeader>
        <CardTitle>Tren kehadiran{today && ` · ${dateLabel(days[0].date)}–${dateLabel(today.date)}`}</CardTitle>
      </CardHeader>
      <CardContent>
        {selected && <>
          <div className="mb-3 flex flex-wrap items-baseline justify-between gap-1 text-xs">
            <span className="font-medium text-muted-foreground">Jumlah karyawan</span>
            <div role="status" className="flex flex-wrap items-center gap-1.5">
              {statuses.map(({ key, label }) => (
                <Badge key={key} variant={key === "present" ? "success" : key === "late" ? "warning" : "default"}
                  className="rounded-[3px] px-2 py-0.5 text-[11px] font-semibold">
                  {selected.date === today?.date && key === "present" ? "Hari ini · " : ""}{label} {number.format(selected[key])}
                </Badge>
              ))}
            </div>
          </div>
          <div className="overflow-x-auto px-1">
            <div className="grid grid-cols-[2rem_1fr] gap-1 py-1" style={{ minWidth: days.length > 7 ? days.length * 22 : undefined }}>
              <div className="flex h-32 flex-col justify-between text-right text-[10px] tabular-nums text-ops-muted" aria-hidden="true">
                {[4, 3, 2, 1, 0].map((tick) => <span key={tick}>{tick * step}</span>)}
              </div>
              <div className="relative">
                <div className="pointer-events-none absolute inset-x-0 top-0 flex h-32 flex-col justify-between" aria-hidden="true">
                  {[4, 3, 2, 1, 0].map((tick) => <span key={tick} className="border-t border-line-soft" />)}
                </div>
                <div className="relative -mt-4 grid" style={{ gridTemplateColumns: `repeat(${days.length}, minmax(0, 1fr))` }}>
                  {days.map((day, index) => (
                    <button key={day.date} type="button" onClick={() => setSelectedDate(day.date)}
                      onFocus={() => setSelectedDate(day.date)} onMouseEnter={() => setSelectedDate(day.date)}
                      aria-pressed={selected.date === day.date}
                      aria-label={`${dateLabel(day.date)} · ${dayLabel(day)}`}
                      className={cn("relative flex min-w-0 flex-col items-center rounded-[3px] pt-4 focus-visible:z-10 focus-visible:outline-2 focus-visible:outline-primary",
                        selected.date === day.date && "bg-info-soft/60")}>
                      {total(day) > 0 && <span aria-hidden="true" className="pointer-events-none absolute text-[10px] font-semibold text-ink"
                        style={{ bottom: `calc(1.75rem + ${(total(day) / max) * 8}rem + 2px)` }}>{number.format(total(day))}</span>}
                      <span className={cn("flex h-32 w-3/5 max-w-7 flex-col justify-end overflow-hidden rounded-t-[2px]",
                        selected.date === day.date && "bg-white/60")}>
                        {[...statuses].reverse().map(({ key, color }) => (
                          <span key={key} className={color} style={{ height: `${(day[key] / max) * 100}%` }} />
                        ))}
                        {!total(day) && <span className={cn("h-1", day.scheduled ? "bg-[#a6b7ca]" : "border-b border-dashed border-line")} />}
                      </span>
                      <span className="mt-2 h-5 whitespace-nowrap text-[10px] text-ops-muted">
                        {day.date === today?.date ? "Hari ini" : (days.length <= 7 || index % 7 === 0) && dateLabel(day.date)}
                      </span>
                    </button>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </>}
        <ul className="mt-4 flex flex-wrap gap-4 text-xs text-ops-muted">
          {statuses.map(({ key, label, color }) => (
            <li key={key} className="flex items-center gap-2">
              <span aria-hidden="true" className={cn("size-2.5 rounded-full", color)} />{label}
            </li>
          ))}
        </ul>
        {days.length > 0 && <details className="mt-4 text-sm">
          <summary className="cursor-pointer font-semibold text-primary">Lihat angka per hari</summary>
          <div className="mt-2 overflow-x-auto">
            <table className="w-full text-left">
              <thead><tr><th scope="col" className="py-2">Tanggal</th>{statuses.map(({ key, label }) => (
                <th key={key} scope="col" className="px-2 text-right">{label}</th>
              ))}<th scope="col" className="px-2 text-right">Shift terjadwal</th></tr></thead>
              <tbody>{days.map((day) => (
                <tr key={day.date} className="border-t border-line-soft">
                  <th scope="row" className="py-2 font-normal text-ink">{dateLabel(day.date)}</th>
                  {statuses.map(({ key }) => <td key={key} className="px-2 text-right tabular-nums">{number.format(day[key])}</td>)}
                  <td className="px-2 text-right tabular-nums">{day.scheduled ? number.format(day.scheduled) : "Tidak terjadwal"}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        </details>}
      </CardContent>
    </Card>
  );
}
