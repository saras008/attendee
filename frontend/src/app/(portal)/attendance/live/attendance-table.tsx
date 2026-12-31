"use client";

import { Button } from "@/components/ui/button";
import { dateLabel, formatTimeWithZone } from "@/lib/timezone";

import {
  duration, initials, REASON_LABELS, SERVICE_LINE_LABELS, STATUS_STYLES, verificationStyle,
  type AttendanceRow,
} from "./model";

export function AttendanceTable({
  rows,
  hidden,
  onDetail,
}: {
  rows: AttendanceRow[];
  hidden: string[];
  onDetail: (record: AttendanceRow["record"]) => void;
}) {
  return (
    <div className="max-h-[65vh] overflow-auto">
      <table className="w-full min-w-[1000px] text-left text-sm">
        <thead className="sticky top-0 z-10 bg-white">
          <tr className="border-b border-slate-200 text-slate-500">
            <th scope="col" className="px-4 py-3 font-semibold">Karyawan</th>
            {!hidden.includes("organization") && <th scope="col" className="px-4 py-3 font-semibold">Organisasi</th>}
            {!hidden.includes("service") && <th scope="col" className="px-4 py-3 font-semibold">Layanan</th>}
            {!hidden.includes("post") && <th scope="col" className="px-4 py-3 font-semibold">Pos atau area</th>}
            <th scope="col" className="px-4 py-3 font-semibold">Site / Lokasi</th>
            <th scope="col" className="px-4 py-3 font-semibold">Shift dan tanggal bertugas</th>
            <th scope="col" className="px-4 py-3 font-semibold">Jam Masuk</th>
            <th scope="col" className="px-4 py-3 font-semibold">Jam Pulang</th>
            {!hidden.includes("late") && <th scope="col" className="px-4 py-3 font-semibold">Keterlambatan</th>}
            {!hidden.includes("duration") && <th scope="col" className="px-4 py-3 font-semibold">Durasi Kerja</th>}
            {!hidden.includes("verification") && <th scope="col" className="px-4 py-3 font-semibold">Verifikasi</th>}
            <th scope="col" className="px-4 py-3 font-semibold">Status</th>
            <th scope="col" className="px-4 py-3 font-semibold">Rincian</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(({ record, site, shift }) => {
            const recordTime = (value: string) => formatTimeWithZone(value, record.office_timezone);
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
                {!hidden.includes("organization") && <td className="px-4 py-3">{record.organization_name ?? "—"}</td>}
                {!hidden.includes("service") && <td className="px-4 py-3">{record.service_line ? SERVICE_LINE_LABELS[record.service_line] ?? "—" : "—"}</td>}
                {!hidden.includes("post") && <td className="px-4 py-3">{record.post_name ?? "—"}</td>}
                <td className="px-4 py-3 text-slate-700">{site}</td>
                <td className="px-4 py-3">
                  {shift === "—" ? (
                    <span className="text-slate-400">—</span>
                  ) : (
                    <span className="inline-flex rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700">
                      {shift}
                    </span>
                  )}
                  {record.attendance_date && (
                    <time dateTime={record.attendance_date} className="mt-1 block whitespace-nowrap text-xs text-slate-600">
                      {dateLabel(record.attendance_date, { day: "numeric", month: "short", year: "numeric" })}
                    </time>
                  )}
                </td>
                <td className="px-4 py-3 font-mono tabular-nums text-slate-800">
                  {record.actual_check_in ? recordTime(record.actual_check_in) : "—"}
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
                {!hidden.includes("late") && <td className="whitespace-nowrap px-4 py-3">
                  {record.actual_check_in && !excluded ? duration(record.late_minutes) : "—"}
                </td>}
                {!hidden.includes("duration") && <td className="whitespace-nowrap px-4 py-3 tabular-nums text-slate-800">
                  {completed ? duration(record.actual_work_minutes) : !excluded && record.actual_check_in && !hasCheckout ? "Berlangsung" : "—"}
                  {completed && record.target_work_minutes != null && (
                    <span className="text-slate-500"> / {duration(record.target_work_minutes)}</span>
                  )}
                  {completed && (record.work_shortfall_minutes ?? 0) > 0 && (
                    <p className="text-xs font-medium text-amber-800">Kurang {duration(record.work_shortfall_minutes)}</p>
                  )}
                </td>}
                {!hidden.includes("verification") && <td className="px-4 py-3">
                  <span className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-medium ${verification.className}`}>
                    {verification.label}
                  </span>
                </td>}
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
