"use client";

import { Button } from "@/components/ui/button";
import { DEFAULT_TIMEZONE, formatTimeWithZone } from "@/lib/timezone";

import {
  duration, initials, REASON_LABELS, STATUS_STYLES, verificationStyle,
  type AttendanceRow,
} from "./model";

function recordTime(value: string | number | Date) {
  return formatTimeWithZone(value, DEFAULT_TIMEZONE);
}

export function AttendanceTable({
  rows,
  onDetail,
}: {
  rows: AttendanceRow[];
  onDetail: (record: AttendanceRow["record"]) => void;
}) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[1000px] text-left text-sm">
        <thead>
          <tr className="border-b border-slate-200 text-slate-500">
            <th scope="col" className="px-4 py-3 font-semibold">Karyawan</th>
            <th scope="col" className="px-4 py-3 font-semibold">Site / Lokasi</th>
            <th scope="col" className="px-4 py-3 font-semibold">Shift</th>
            <th scope="col" className="px-4 py-3 font-semibold">Jam Masuk</th>
            <th scope="col" className="px-4 py-3 font-semibold">Jam Pulang</th>
            <th scope="col" className="px-4 py-3 font-semibold">Durasi Kerja</th>
            <th scope="col" className="px-4 py-3 font-semibold">Verifikasi</th>
            <th scope="col" className="px-4 py-3 font-semibold">Status</th>
            <th scope="col" className="px-4 py-3 font-semibold">Rincian</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(({ record, site, shift }) => {
            const status = STATUS_STYLES[record.attendance_status] ?? {
              label: record.attendance_status,
              className: "bg-slate-100 text-slate-700",
            };
            const verification = verificationStyle(record.verification_status);
            const needsReview = record.attendance_status === "pending_review" || record.approval_status === "pending";
            const excluded = ["rejected", "cancelled"].includes(record.attendance_status);
            const hasCheckout = Boolean(record.actual_check_out && record.actual_check_in);
            const completed = hasCheckout && !excluded;
            const active = !excluded && Boolean(record.actual_check_in) && !record.actual_check_out;
            return (
              <tr key={record.id} className="border-b border-slate-100 hover:bg-slate-50">
                <td className="px-4 py-3">
                  <div className="flex items-center gap-3">
                    <span className="flex size-9 items-center justify-center rounded-full bg-slate-100 text-xs font-semibold text-slate-700">
                      {initials(record.employee_name)}
                    </span>
                    <div className="min-w-0">
                      <p className="truncate font-medium text-slate-900">{record.employee_name ?? "—"}</p>
                      <p className="truncate text-xs text-slate-500">{record.employee_number ?? "—"}</p>
                    </div>
                  </div>
                </td>
                <td className="px-4 py-3 text-slate-700">{site}</td>
                <td className="px-4 py-3">
                  {shift === "—" ? (
                    <span className="text-slate-400">—</span>
                  ) : (
                    <span className="inline-flex rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700">
                      {shift}
                    </span>
                  )}
                </td>
                <td className="px-4 py-3 font-mono tabular-nums text-slate-800">
                  {record.actual_check_in ? recordTime(record.actual_check_in) : "—"}
                  {record.attendance_status === "late" && record.late_minutes > 0 ? (
                    <span className="ml-1 text-amber-700">(+{record.late_minutes}m)</span>
                  ) : null}
                </td>
                <td className="whitespace-nowrap px-4 py-3 font-mono tabular-nums text-slate-800">
                  {record.actual_check_out ? recordTime(record.actual_check_out) : "—"}
                  {record.scheduled_check_out && (
                    <p className="font-sans text-xs text-slate-500">Jadwal {recordTime(record.scheduled_check_out)}</p>
                  )}
                  {completed && record.early_departure_minutes > 0 && (
                    <p className="font-sans text-xs font-medium text-amber-800">
                      Pulang lebih awal {duration(record.early_departure_minutes)}
                    </p>
                  )}
                </td>
                <td className="whitespace-nowrap px-4 py-3 tabular-nums text-slate-800">
                  {completed ? duration(record.actual_work_minutes) : !excluded && record.actual_check_in && !hasCheckout ? "Berlangsung" : "—"}
                  {completed && record.target_work_minutes != null && (
                    <span className="text-slate-500"> / {duration(record.target_work_minutes)}</span>
                  )}
                  {completed && (record.work_shortfall_minutes ?? 0) > 0 && (
                    <p className="text-xs font-medium text-amber-800">Kurang {duration(record.work_shortfall_minutes)}</p>
                  )}
                </td>
                <td className="px-4 py-3">
                  <span className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-medium ${verification.className}`}>
                    {verification.label}
                  </span>
                </td>
                <td className="px-4 py-3">
                  <span className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-medium ${status.className}`}>
                    {status.label}
                  </span>
                  {completed && (
                    <p className="mt-1 text-xs text-slate-600">Sudah pulang</p>
                  )}
                  {active && (
                    <p className="mt-1 text-xs text-slate-600">Sedang bekerja</p>
                  )}
                  {needsReview ? (
                    <p className="mt-1 max-w-[220px] text-xs text-sky-800">
                      {record.exception_codes?.length
                        ? record.exception_codes
                            .map((code) => REASON_LABELS[code] ?? code)
                            .join(" · ")
                        : "Bukti perlu diperiksa tim HR"}
                    </p>
                  ) : null}
                </td>
                <td className="px-4 py-3">
                  <Button size="sm" variant="outline" onClick={() => onDetail(record)}>Detail</Button>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
