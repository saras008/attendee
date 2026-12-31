import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Alert } from "@/components/ui/feedback";
import { Select } from "@/components/ui/select";
import { shiftHours } from "./shift-cell";
import { api } from "@/lib/api/client";
import { dateLabel, timestampIn, zoneLabel } from "@/lib/timezone";

const labels = {
  pending: "Belum merespons", read: "Sudah dibaca", ready: "Siap", issue: "Kendala", swap: "Meminta tukar shift",
};
type Response = {
  employee_id: string;
  employee_name: string;
  work_date: string;
  shift_id: string;
  shift_name: string;
  start_time: string;
  end_time: string;
  crosses_midnight: boolean;
  status: keyof typeof labels;
  note: string | null;
  responded_at: string | null;
};
type Props = { office: string; week: string; scope: string; zone: string; published: string };

export function PublicationResponses({ office, week, scope, zone, published }: Props) {
  const [open, setOpen] = useState(false);
  const [filter, setFilter] = useState("");
  const [limit, setLimit] = useState(20);
  const responses = useQuery({
    queryKey: ["shift-matrix", scope, "responses", office, week, published],
    queryFn: () => api.get<Response[]>("shift-matrix/responses", { params: { office_id: office, week_start: week } }),
    enabled: open,
    gcTime: 0,
    retry: false,
    staleTime: 0,
  });
  const rows = responses.isSuccess ? responses.data : [];
  const filtered = rows.filter(row => !filter || row.status === filter);

  return <section className="space-y-3 rounded-lg border bg-white p-4 text-sm">
    <button className="w-full text-left text-base font-semibold" type="button" aria-expanded={open}
      onClick={() => setOpen(!open)}>Konfirmasi jadwal terbit {open ? "−" : "+"}</button>
    {open && <>
      <p>Semua penugasan terbit dalam kewenangan Anda. Belum merespons tidak berarti menolak atau mangkir.</p>
      <div className="flex flex-wrap items-center gap-2">
        <Select className="w-auto" aria-label="Status konfirmasi" value={filter}
          onChange={e => { setFilter(e.target.value); setLimit(20); }}>
          <option value="">Semua status ({rows.length})</option>
          {Object.entries(labels).map(([key, label]) => <option key={key} value={key}>
            {label} ({rows.filter(row => row.status === key).length})
          </option>)}
        </Select>
        <Button variant="outline" size="sm" disabled={responses.isFetching} onClick={() => responses.refetch()}>
          {responses.isFetching ? "Memuat…" : "Perbarui respons"}
        </Button>
      </div>
      {responses.isError && <Alert variant="destructive">Respons jadwal gagal dimuat. Perbarui untuk mencoba lagi.</Alert>}
      {responses.isSuccess && !filtered.length && <p>Belum ada penugasan dengan status ini.</p>}
      {!!filtered.length && <div className="max-h-80 overflow-auto">
        <table className="w-full text-left [&_td]:p-2 [&_th]:p-2">
          <caption className="sr-only">Respons per penugasan</caption>
          <thead className="sticky top-0 bg-slate-50"><tr>
            <th>Personel</th><th>Tanggal bertugas</th><th>Shift</th><th>Status</th><th>Respons ({zoneLabel(zone)})</th><th>Catatan</th>
          </tr></thead>
          <tbody>{filtered.slice(0, limit).map(row =>
            <tr className="border-t" key={[row.employee_id, row.work_date, row.shift_id].join("/")}>
              <td>{row.employee_name}</td><td>{dateLabel(row.work_date)}</td><td>{row.shift_name}<span className="block text-xs">{shiftHours(row)}</span></td>
              <td>{labels[row.status]}</td>
              <td>{row.responded_at ? timestampIn(zone).format(new Date(row.responded_at)) : "—"}</td>
              <td className="max-w-80 whitespace-pre-wrap break-words">{row.note || "—"}</td>
            </tr>)}</tbody>
        </table>
      </div>}
      {filtered.length > limit && <Button variant="outline" onClick={() => setLimit(limit + 20)}>Tampilkan lebih banyak</Button>}
    </>}
  </section>;
}
