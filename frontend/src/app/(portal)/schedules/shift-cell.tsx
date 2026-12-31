import { useState } from "react";
import { Button } from "@/components/ui/button";
import { DialogDescription, DialogFooter, DialogTitle } from "@/components/ui/dialog";
import { Alert } from "@/components/ui/feedback";
import { Select } from "@/components/ui/select";
import type { ShiftMatrixRow, ShiftMatrixShift } from "@/lib/api/types";
import { dateLabel } from "@/lib/timezone";

export type CellValue = { shift_id: string | null } | { shift_ids: string[] } | { clear: true };

export function shiftHours(shift: Pick<ShiftMatrixShift, "crosses_midnight" | "start_time" | "end_time">) {
  const overnight = shift.crosses_midnight || shift.end_time <= shift.start_time;
  return `${shift.start_time.slice(0, 5)}–${shift.end_time.slice(0, 5)}${overnight ? " +1" : ""}`;
}

// Missing date = unscheduled. An explicitly empty list is a scheduled day off.
export function shiftIds(row: ShiftMatrixRow, date: string) {
  if (row.shift_ids) return row.shift_ids[date];
  if (!Object.hasOwn(row.cells, date)) return undefined;
  const id = row.cells[date];
  return id ? [id] : [];
}

export function leaveLabel(row: ShiftMatrixRow, date: string) {
  if (!row.leave_dates.includes(date)) return null;
  switch (row.leave_types?.[date]) {
    case "annual": return "Cuti disetujui";
    case "permission": return "Izin disetujui";
    case "sick": return "Sakit disetujui";
    default: return "Izin atau cuti disetujui";
  }
}

export function ShiftCellEditor({ row, date, shifts, busy, stale, save }: {
  row: ShiftMatrixRow;
  date: string;
  shifts: ShiftMatrixShift[];
  busy: boolean;
  stale: boolean;
  save: (value: CellValue) => void;
}) {
  const previous = shiftIds(row, date);
  const leave = leaveLabel(row, date);
  const [choices, setChoices] = useState<string[]>(() =>
    !previous ? ["clear"] : previous.length ? previous : ["off"]);
  const active = shifts.filter(s => s.active);
  const single = choices.length === 1;
  const off = single && choices[0] === "off";
  const clear = single && choices[0] === "clear";
  const valid = off || clear || (!leave && new Set(choices).size === choices.length &&
    choices.every(id => active.some(s => s.id === id)));
  const changed = clear ? previous !== undefined : off ? previous?.length !== 0 :
    previous?.length !== choices.length || choices.some((id, i) => id !== previous[i]);

  return (
    <>
      <DialogTitle>Penugasan harian</DialogTitle>
      <DialogDescription>{row.full_name} · {dateLabel(date, { weekday: "long", day: "numeric", month: "long", year: "numeric" })}</DialogDescription>
      {leave && <Alert variant="info">{leave}. Anda hanya dapat mengosongkan jadwal atau memilih libur.</Alert>}
      {stale && <Alert variant="warning">Draf berubah. Tutup dan buka kembali sel untuk memeriksa versi terbaru.</Alert>}
      {row.warnings[date]?.map(issue => <p key={issue} className="text-sm text-amber-800">{issue}</p>)}
      <fieldset className="space-y-3" disabled={busy || stale}>
        {choices.map((choice, index) => {
          const current = shifts.find(s => s.id === choice);
          return (
            <div key={index} className="flex flex-wrap items-end gap-2">
              <label className="min-w-0 flex-1 text-sm">Penugasan {index + 1}
                <Select aria-label={index === 0 ? "Shift atau libur" : `Shift ke-${index + 1}`} value={choice}
                  onChange={event => setChoices(choices.map((id, i) => i === index ? event.target.value : id))}>
                  {single ? <>
                    <option value="clear">Kosong · Belum diisi</option>
                    <option value="off">OFF · Libur</option>
                  </> : <option value="" disabled>Pilih shift</option>}
                  {choice && choice !== "off" && choice !== "clear" && !current?.active &&
                    <option value={choice} disabled>{current?.name ?? "Template"} · Tidak aktif</option>}
                  {active.map(shift => (
                    <option key={shift.id} value={shift.id} disabled={!!leave || (choice !== shift.id && choices.includes(shift.id))}>
                      {shift.code} · {shift.name} · {shiftHours(shift)}
                    </option>
                  ))}
                </Select>
              </label>
              {!single && <Button variant="outline" aria-label={`Hapus penugasan ${index + 1}`}
                onClick={() => setChoices(choices.filter((_, i) => i !== index))}>Hapus</Button>}
            </div>
          );
        })}
        {!leave && !off && !clear && choices.length < Math.min(active.length, 8) &&
          <Button variant="outline" disabled={!valid} onClick={() => setChoices([...choices, ""])}>Tambah shift</Button>}
      </fieldset>
      <p className="text-xs text-slate-600">+1 berarti selesai keesokan hari. Pengisian otomatis melewati libur dan izin yang disetujui. Mengubah draf membatalkan persetujuan sebelumnya.</p>
      <DialogFooter>
        <Button disabled={busy || stale || !valid || !changed} onClick={() => save(
          clear ? { clear: true } : single ? { shift_id: off ? null : choices[0] } : { shift_ids: choices },
        )}>Simpan ke draf</Button>
      </DialogFooter>
    </>
  );
}
