import { useImperativeHandle, useRef, useState, type Ref } from "react";
import { Copy, ClipboardPaste, Redo2, Undo2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import type { ShiftMatrixResponse, ShiftMatrixRow } from "@/lib/api/types";
import { dateLabel } from "@/lib/timezone";
import { minutesLabel, monday, weekday, type Period } from "./calendar-period";
import { leaveLabel, shiftHours, shiftIds, ShiftCellEditor } from "./shift-cell";
import { cellKey, useCalendarEdits, type Cell } from "./use-calendar-edits";

const colors = ["bg-sky-50 text-sky-900", "bg-amber-50 text-amber-900", "bg-violet-50 text-violet-900", "bg-teal-50 text-teal-900"];
const services: Record<string, string> = { security: "Sekuriti", cleaning: "Kebersihan", manpower: "Tenaga kerja", driver: "Driver" };

export type GridActions = { open: (row: ShiftMatrixRow, date: string) => void };

type Props = {
  ref: Ref<GridActions>;
  calendars: ShiftMatrixResponse[];
  dates: string[];
  period: Period;
  enabled: boolean;
  selected: string[];
  setSelected: (ids: string[]) => void;
  invalidate: () => Promise<unknown>;
};
type Snapshot = { version: string; cells: Cell[] };

export function CalendarGrid({ ref, calendars, dates, period, enabled, selected, setSelected, invalidate }: Props) {
  const [editor, setEditor] = useState<{ version: string; row: ShiftMatrixRow; cell: Cell }>();
  const [picking, setPicking] = useState(false);
  const [selection, setSelection] = useState<Snapshot>();
  const [clipboard, setClipboard] = useState<Snapshot>();
  const dragged = useRef<Snapshot | null>(null);
  const [notice, setNotice] = useState("");
  const edits = useCalendarEdits(calendars, invalidate, () => {
    setSelection(undefined);
    setClipboard(undefined);
    setEditor(undefined);
    setNotice("");
  });
  const { update, version } = edits;
  const busy = !enabled || update.isPending;
  const chosen = selection?.version === version ? selection.cells : [];
  const copied = clipboard?.version === version ? clipboard.cells : [];
  const keys = new Set(chosen.map(cellKey));
  const weeks = new Map(calendars.map(w => [w.week_start, w]));
  const employees = new Map(calendars.flatMap(w => w.rows.map(row => [row.employee_id, row] as const)));
  const rows = new Map(calendars.flatMap(w => w.rows.map(row => [row.employee_id + "/" + w.week_start, row] as const)));
  const shifts = new Map(calendars[0].shifts.map((shift, index) => [shift.id, { shift, index }]));
  const coverage = calendars.flatMap(w => w.coverage ?? []).filter(target => dates.includes(target.date));
  const editorWeek = editor && weeks.get(monday(editor.cell.work_date));

  useImperativeHandle(ref, () => ({
    open(row, date) {
      setEditor({ version, row, cell: {
        employee_id: row.employee_id, work_date: date, shift_ids: shiftIds(row, date) ?? null,
      } });
    },
  }));

  function choose(cell: Cell) {
    setNotice("");
    setSelection({ version, cells: keys.has(cellKey(cell))
      ? chosen.filter(c => cellKey(c) !== cellKey(cell)) : [...chosen, cell] });
  }
  function apply(cells: Cell[]) {
    if (busy || !cells.length) return;
    if (cells.some(c => c.shift_ids?.length &&
      rows.get(c.employee_id + "/" + monday(c.work_date))?.leave_dates.includes(c.work_date))) {
      setNotice("Pilih tujuan tanpa cuti, izin atau sakit yang disetujui.");
      return;
    }
    update.mutate({ cells });
  }
  function swap(first: Cell, second: Cell) {
    if (cellKey(first) !== cellKey(second)) {
      apply([{ ...first, shift_ids: second.shift_ids }, { ...second, shift_ids: first.shift_ids }]);
    }
  }

  if (!employees.size && !coverage.length) return <p className="p-8 text-center text-sm">Tidak ada karyawan dalam pilihan ini.</p>;
  return <>
    <div className="space-y-2 border-b p-3 text-sm">
      <div className="flex flex-wrap gap-2">
        <Button size="sm" disabled={busy} aria-pressed={picking} variant={picking ? "default" : "outline"}
          onClick={() => { setPicking(!picking); setSelection(undefined); setNotice(""); }}>
          {picking ? "Selesai memilih" : "Pilih sel"}
        </Button>
        {picking && <>
          <Button size="sm" variant="outline" disabled={busy || !chosen.length}
            onClick={() => { setClipboard({ version, cells: chosen }); setSelection(undefined); setNotice(""); }}>
            <Copy />Salin
          </Button>
          <Button size="sm" variant="outline" disabled={busy || !chosen.length || !copied.length || (copied.length !== 1 && copied.length !== chosen.length)}
            onClick={() => apply(chosen.map((cell, i) => ({ ...cell, shift_ids: copied[i % copied.length].shift_ids })))}>
            <ClipboardPaste />Tempel
          </Button>
          <Button size="sm" variant="outline" disabled={busy || chosen.length !== 2}
            onClick={() => swap(chosen[0], chosen[1])}>Tukar dua sel</Button>
          <Button size="sm" variant="outline" disabled={busy || !chosen.length}
            onClick={() => setSelection(undefined)}>Hapus pilihan sel</Button>
        </>}
        <Button size="sm" variant="outline" disabled={busy || !edits.canUndo} onClick={edits.undo}><Undo2 />Batalkan</Button>
        <Button size="sm" variant="outline" disabled={busy || !edits.canRedo} onClick={edits.redo}><Redo2 />Ulangi</Button>
      </div>
      <p className="text-xs text-slate-600" aria-live="polite">
        {notice || (picking
          ? `${chosen.length} dipilih · ${copied.length} disalin. Tempel satu sel ke banyak tujuan atau pilih jumlah yang sama sesuai urutan. Isi tujuan akan diganti.`
          : "Klik untuk menyunting atau seret untuk menukar isi dua sel. Riwayat berlaku selama tampilan dan versi draf tetap sama.")}
      </p>
    </div>
    <div role="region" aria-label="Tabel jadwal" tabIndex={0} className="max-h-[65vh] overflow-auto">
      <table className="w-full table-fixed border-separate border-spacing-0 text-sm" style={{ minWidth: (21 + 7 * dates.length) + "rem" }}>
        <caption className="sr-only">Jadwal {calendars[0].office_name}</caption>
        <thead className="sticky top-0 z-20">
          <tr>
            <th scope="col" className="sticky left-0 z-10 w-48 border-b border-r bg-slate-50 px-4 py-3 text-left">Karyawan</th>
            {dates.map(date => {
              const week = weeks.get(monday(date));
              const today = date === week?.today;
              return <th scope="col" key={date} aria-current={today ? "date" : undefined}
                className={`border-b py-2 ${today ? "bg-blue-100 text-blue-900" : weekday(date) > 4 ? "bg-slate-100" : "bg-slate-50"}`}>
                {dateLabel(date, { weekday: "short", day: "numeric", month: "short" })}
                {period !== "week" && <span className="block text-xs font-normal">{week?.status === "published" ? "Terbit" : week?.published_at ? "Draf revisi" : "Draf"}</span>}
              </th>;
            })}
            <th scope="col" className="w-32 border-b bg-slate-50 px-3 text-right">Total</th>
          </tr>
        </thead>
        <tbody>
          {[...employees.values()].map(employee => {
            const id = employee.employee_id;
            const total = period === "week" ? employee.total_minutes : dates.reduce((sum, date) => {
              const row = rows.get(id + "/" + monday(date));
              if (!row || leaveLabel(row, date)) return sum;
              return sum + (shiftIds(row, date) ?? []).reduce((n, sid) => n + (shifts.get(sid)?.shift.paid_minutes ?? 0), 0);
            }, 0);
            const overtime = calendars.map(w => ({ start: w.week_start, minutes: rows.get(id + "/" + w.week_start)?.overtime_minutes ?? 0 }))
              .filter(entry => entry.minutes > 0);
            return <tr key={id}>
              <th scope="row" className="sticky left-0 z-10 border-b border-r bg-white px-4 py-3 text-left font-medium">
                <label className="flex items-center gap-2">
                  {period === "week" && <input type="checkbox" aria-label={`Pilih ${employee.full_name} untuk pengisian`}
                    checked={selected.includes(id)} disabled={busy || (selected.length >= 500 && !selected.includes(id))}
                    onChange={event => setSelected(event.target.checked ? [...selected, id] : selected.filter(item => item !== id))} />}
                  {employee.full_name}
                </label>
                <span className="block text-xs font-normal text-slate-600">{employee.employee_number}{employee.position_name && " · " + employee.position_name}</span>
              </th>
              {dates.map(date => {
                const row = rows.get(id + "/" + monday(date));
                if (!row) return <td key={date} className="border-b text-center text-xs text-slate-500">Di luar pilihan</td>;
                const ids = shiftIds(row, date);
                const cell = { employee_id: id, work_date: date, shift_ids: ids ?? null };
                const entries = ids?.map(sid => shifts.get(sid)) ?? [];
                const leave = leaveLabel(row, date);
                const label = entries.length ? entries.map(item => item?.shift.code ?? "Template tidak tersedia").join(" + ")
                  : ids ? "OFF · Libur" : leave ? "" : "Belum diisi";
                const issues = row.warnings[date] ?? [];
                const color = leave ? "bg-emerald-50 text-emerald-900" : entries[0] ? colors[entries[0].index % colors.length] : "bg-slate-100 text-slate-700";
                const chosenIndex = chosen.findIndex(c => cellKey(c) === cellKey(cell));
                return <td key={date} className={`border-b p-1.5 ${weekday(date) > 4 ? "bg-slate-50" : ""}`}>
                  <button type="button" disabled={busy} aria-pressed={picking ? chosenIndex >= 0 : undefined}
                    onClick={() => picking ? choose(cell) : setEditor({ version, row, cell })}
                    draggable={!busy && !picking}
                    onDragStart={event => {
                      dragged.current = { version, cells: [cell] };
                      event.dataTransfer.setData("text/plain", "jadwal");
                      event.dataTransfer.effectAllowed = "move";
                    }}
                    onDragEnd={() => { dragged.current = null; }}
                    onDragOver={event => { if (dragged.current?.version === version) event.preventDefault(); }}
                    onDrop={event => {
                      event.preventDefault();
                      if (!picking && dragged.current?.version === version) swap(dragged.current.cells[0], cell);
                      dragged.current = null;
                    }}
                    aria-label={`${row.full_name}, ${dateLabel(date)}, ${leave ? leave + ", " : ""}${label}${issues.length ? ", " + issues.join(", ") : ""}`}
                    className={`flex min-h-12 w-full flex-col items-center justify-center rounded-md px-1 text-xs font-medium hover:ring-1 aria-pressed:ring-2 aria-pressed:ring-blue-600 ${color}`}>
                    {chosenIndex >= 0 && <span className="font-bold text-blue-800">#{chosenIndex + 1}</span>}
                    {leave && <span>{leave}</span>}
                    {!entries.length ? label : entries.map((item, i) => <span key={i} className="w-full py-0.5 [&+span]:border-t">
                      {item ? <>{item.shift.code}{!item.shift.active && " · Tidak aktif"}
                        <span className="block font-normal tabular-nums">{shiftHours(item.shift)}</span></> : "Template tidak tersedia"}
                    </span>)}
                    {issues.some(issue => issue !== "Jadwal belum diisi") && <span className="underline decoration-dotted">Periksa</span>}
                  </button>
                </td>;
              })}
              <td className="border-b px-3 text-right font-medium tabular-nums">
                {minutesLabel(total)}
                {overtime.map(item => <span key={item.start} className="block text-xs text-amber-800">
                  Potensi lembur minggu {dateLabel(item.start)} · {minutesLabel(item.minutes)}
                </span>)}
              </td>
            </tr>;
          })}
        </tbody>
      </table>
    </div>
    <details className="border-t p-3 text-sm">
      <summary className="cursor-pointer font-medium">Kebutuhan per shift · {coverage.filter(c => c.shortage > 0).length} target belum terpenuhi</summary>
      {!coverage.length && <p className="pt-2">Belum ada target pada pilihan ini.</p>}
      <div className="max-h-64 overflow-auto">
        {!!coverage.length && <table className="w-full text-left">
          <thead><tr>{["Tanggal", "Shift", "Layanan / tujuan", "Kebutuhan", "Terjadwal", "Kurang"].map(title => <th className="p-2" key={title}>{title}</th>)}</tr></thead>
          <tbody>{coverage.map((c, i) => <tr key={i} className="border-t">
            <td className="p-2">{dateLabel(c.date)}</td><td>{shifts.get(c.shift_id)?.shift.name}</td>
            <td>{services[c.service_line]} {c.destination_name}{c.critical && " · Kritis"}</td><td>{c.required}</td><td>{c.scheduled}</td>
            <td className={c.shortage ? "font-medium text-red-700" : ""}>{c.shortage}</td>
          </tr>)}</tbody>
        </table>}
      </div>
    </details>
    <Dialog open={!!editor} onOpenChange={open => { if (!open && !busy) setEditor(undefined); }}>
      <DialogContent className="max-h-[85vh] overflow-auto">
        {editor && <ShiftCellEditor row={editor.row} date={editor.cell.work_date} shifts={editorWeek?.shifts ?? []}
          busy={busy} stale={version !== editor.version}
          save={value => {
            const shift_ids = "clear" in value ? null : "shift_ids" in value ? value.shift_ids : value.shift_id ? [value.shift_id] : [];
            update.mutate({ cells: [{ ...editor.cell, shift_ids }], single: { before: editor.cell, value } });
          }} />}
      </DialogContent>
    </Dialog>
  </>;
}
