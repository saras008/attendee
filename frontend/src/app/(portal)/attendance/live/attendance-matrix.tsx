import type { AttendanceRecord } from "@/lib/api/types";
import { dateLabel, formatTimeWithZone } from "@/lib/timezone";

import { STATUS_STYLES } from "./model";

export type MatrixRow = Pick<AttendanceRecord, "employee_id" | "employee_name" | "employee_number"> & {
  records: AttendanceRecord[];
};

const codes: Record<string, string> = {
  present: "H", late: "T", pending_review: "PT", absent: "TH",
  rejected: "D", corrected: "K", cancelled: "B",
};

export function monthDays(day: string) {
  const month = day.slice(0, 7);
  const [year, number] = month.split("-").map(Number);
  const count = new Date(Date.UTC(year, number, 0)).getUTCDate();
  return Array.from({ length: count }, (_, index) => month + "-" + String(index + 1).padStart(2, "0"));
}

export function AttendanceMatrix({ rows, days, onDetail }: {
  rows: MatrixRow[];
  days: string[];
  onDetail: (record: AttendanceRecord) => void;
}) {
  const month = dateLabel(days[0], { month: "long", year: "numeric" });
  return (
    <>
      <div className="flex flex-wrap gap-3 p-4 text-xs text-slate-700">
        {Object.entries(codes).map(([status, code]) => (
          <span key={status}><strong>{code}</strong> {STATUS_STYLES[status].label}</span>
        ))}
        <span>— Tidak ada catatan yang cocok</span>
      </div>
      <div className="max-h-[65vh] overflow-auto">
        <table className="w-full border-separate border-spacing-0 text-sm" aria-label={`Matriks Kehadiran ${month}`}>
          <thead className="sticky top-0 z-10 bg-slate-100">
            <tr>
              <th className="sticky left-0 bg-slate-100 p-3 text-left" scope="col">{month}</th>
              {days.map((day) => <th key={day} scope="col" className="min-w-14 p-2">
                <time dateTime={day}>{day.slice(-2)}</time>
              </th>)}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => {
              const byDay = new Map<string, AttendanceRecord[]>();
              for (const record of row.records) {
                if (!record.attendance_date) continue;
                const shifts = byDay.get(record.attendance_date) ?? [];
                shifts.push(record);
                byDay.set(record.attendance_date, shifts);
              }
              return (
                <tr key={row.employee_id}>
                  <th scope="row" className="sticky left-0 max-w-48 border-b bg-white p-3 text-left">
                    <div className="truncate">{row.employee_name ?? "—"}</div>
                    <div className="text-xs font-normal text-slate-600">{row.employee_number}</div>
                  </th>
                  {days.map((day) => (
                    <td key={day} className="border-b border-l p-1 text-center text-slate-400">
                      {byDay.get(day)?.map((record, index) => {
                        const status = STATUS_STYLES[record.attendance_status];
                        const start = record.scheduled_check_in ?? record.actual_check_in;
                        const label = [
                          row.employee_name, day, `Penugasan ${index + 1}`, record.shift_name,
                          record.office_name, start && formatTimeWithZone(start, record.office_timezone),
                          status?.label ?? record.attendance_status,
                        ].filter(Boolean).join(" · ");
                        return (
                          <button type="button" key={record.id} title={label} aria-label={label}
                            className={`my-1 block min-h-9 w-full rounded px-2 font-semibold hover:underline ${status?.className ?? "bg-slate-100 text-slate-800"}`}
                            onClick={() => onDetail(record)}>
                            {codes[record.attendance_status] ?? record.attendance_status}
                          </button>
                        );
                      }) ?? "—"}
                    </td>
                  ))}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </>
  );
}
