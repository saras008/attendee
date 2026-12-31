import type { MatrixCoverage, ShiftMatrixShift } from "@/lib/api/types";
import { dateLabel } from "@/lib/timezone";
import { shiftHours } from "./shift-cell";

const services: Record<string, string> = {
  security: "Sekuriti", cleaning: "Kebersihan", manpower: "Tenaga kerja", driver: "Driver",
};

export function Shortages({ items, shifts }: { items: MatrixCoverage[]; shifts: ShiftMatrixShift[] }) {
  return <ul className="max-h-52 space-y-2 overflow-auto text-sm">
    {items.map((item, index) => {
      const shift = shifts.find(s => s.id === item.shift_id);
      return <li key={index} className="border-l-2 border-amber-500 pl-2">
        <p>{dateLabel(item.date, { day: "numeric", month: "short", year: "numeric" })} · {services[item.service_line] ?? item.service_line}
          {" · "}{item.destination_name ?? "Seluruh lokasi"} · {shift ? shift.name + " " + shiftHours(shift) : "Template tidak tersedia"}</p>
        <p className="font-medium">{item.scheduled} dari {item.required} terjadwal · Kurang {item.shortage}
          {item.critical && <span className="text-red-700"> · Kritis</span>}</p>
      </li>;
    })}
  </ul>;
}
