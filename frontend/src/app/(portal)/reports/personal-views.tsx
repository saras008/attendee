"use client";

import { useMemo, useState } from "react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
} from "@/components/ui/dialog";
import { cn } from "@/lib/utils";
import type { PersonalReport, ReportEntry } from "@/lib/api/types";

const colors: Record<string, string> = {
  H: "bg-emerald-100 text-emerald-900",
  T: "bg-amber-100 text-amber-900",
  A: "bg-red-100 text-red-900",
  P: "bg-purple-100 text-purple-900",
  S: "bg-sky-100 text-sky-900",
  C: "bg-blue-100 text-blue-900",
  I: "bg-cyan-100 text-cyan-900",
};
const labelDate = (s: string) => s.split("-").reverse().join("/");
const stamp = (s: string | null) =>
  s ? labelDate(s.slice(0, 10)) + " " + s.slice(11, 16) : "—";
const rate = (v: number | null) =>
  v == null ? "—" : v.toLocaleString("id-ID") + "%";
const approval: Record<string, string> = {
  approved: "Disetujui",
  rejected: "Ditolak",
  pending: "Menunggu",
  not_required: "Tidak diperlukan",
  not_applicable: "Tidak berlaku",
};
const columns = {
  date: "Tanggal bertugas",
  office: "Lokasi",
  shift: "Shift",
  start: "Jadwal masuk",
  end: "Jadwal pulang",
  check_in: "Masuk",
  check_out: "Pulang",
  zone: "Zona waktu",
  code: "Status",
  work: "Kerja (menit)",
  late: "Telat (menit)",
  early: "Pulang awal (menit)",
  overtime: "Lembur (menit)",
  approval: "Persetujuan",
};
type Column = keyof typeof columns;
const keys = Object.keys(columns) as Column[];
function value(entry: ReportEntry, k: Column, data: PersonalReport) {
  if (k === "code")
    return (
      data.legend[entry.code] + (entry.review ? " · Tinjau penugasan" : "")
    );
  if (k === "date") return labelDate(entry.date);
  if (k === "approval") return approval[entry.approval ?? ""] ?? "—";
  if (k === "start" || k === "end" || k === "check_in" || k === "check_out")
    return stamp(entry[k]);
  return entry[k] ?? "—";
}

export function PersonalViews({
  data,
  view,
  userId,
  summary,
}: {
  data: PersonalReport;
  view: string;
  userId: string;
  summary: Record<string, number | null>;
}) {
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(0);
  const [focus, setFocus] = useState<number[]>([]);
  const months = [...new Set(data.days.map((d) => d.slice(0, 7)))];
  const [month, setMonth] = useState(months[0]);
  const days = data.days.filter((day) => day.startsWith(month));
  const storage = "reports:columns:" + userId;
  const [visible, setVisible] = useState<Column[]>(() => {
    try {
      const saved = JSON.parse(localStorage.getItem(storage) ?? "null");
      if (Array.isArray(saved) && saved.length)
        return keys.filter((k) => saved.includes(k));
    } catch {}
    return [
      "date",
      "office",
      "check_in",
      "check_out",
      "zone",
      "code",
      "late",
      "early",
    ];
  });
  const people = useMemo(
    () => new Map(data.people.map((p) => [p.id, p])),
    [data],
  );
  const found = data.people.filter((p) =>
    (p.name + " " + p.number)
      .toLocaleLowerCase("id")
      .includes(search.trim().toLocaleLowerCase("id")),
  );
  const ids = new Set(found.map((p) => p.id));
  const matrix = view === "Matriks";
  const detail = view === "Detail" || view === "Kedisiplinan";
  const entries = detail
    ? data.entries
        .map((e, i) => ({ e, i }))
        .filter(
          ({ e }) =>
            ids.has(e.person) &&
            (view !== "Kedisiplinan" || e.code === "T" || !!e.early),
        )
        .sort((a, b) => a.e.date.localeCompare(b.e.date))
    : [];
  const count = detail ? entries.length : found.length;
  const start = page * 20;
  const first = focus.length ? data.entries[focus[0]] : null;
  const selected = first ? people.get(first.person) : null;
  return (
    <section className="min-w-0 space-y-4">
      {view === "Kedisiplinan" && (
        <div className="rounded-md bg-muted p-4 text-sm">
          <strong>
            {data.late_people} personel terlambat · {data.repeated} berulang
          </strong>
          <p className="my-2">
            {summary.late} kejadian terlambat ·{" "}
            {summary.late_minutes_total ?? 0} menit total ·{" "}
            {summary.early_departures ?? 0} kejadian pulang awal
          </p>
          <p className="text-xs text-muted-foreground">
            Minimal 3 kejadian dalam 30 hari berturut-turut di rentang terpilih.
            Tabel memuat kejadian terlambat atau pulang awal.
          </p>
        </div>
      )}
      <div className="flex flex-wrap items-center gap-3">
        <input
          aria-label="Cari personel"
          placeholder="Cari nama atau NIK"
          className="w-full rounded-md border bg-background p-2 text-sm sm:w-60"
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
            setPage(0);
          }}
        />
        {matrix && (
          <select
            aria-label="Bulan matriks"
            className="rounded border bg-background p-2 text-sm"
            value={month}
            onChange={(e) => setMonth(e.target.value)}
          >
            {months.map((m) => (
              <option key={m} value={m}>
                {new Date(m + "-01T12:00:00Z").toLocaleDateString("id-ID", {
                  month: "long",
                  year: "numeric",
                  timeZone: "UTC",
                })}
              </option>
            ))}
          </select>
        )}
        <span className="text-xs text-muted-foreground">
          {count} {detail ? "entri" : "personel"} · pencarian hanya pada
          tampilan
        </span>
      </div>
      {detail && (
        <details>
          <summary className="cursor-pointer text-sm font-medium">
            Pilih kolom
          </summary>
          <div className="flex flex-wrap gap-3 py-3">
            {keys.map((k) => (
              <label key={k} className="flex items-center gap-1 text-xs">
                <input
                  type="checkbox"
                  checked={visible.includes(k)}
                  disabled={visible.length === 1 && visible.includes(k)}
                  onChange={() => {
                    const next = keys.filter((c) =>
                      c === k ? !visible.includes(c) : visible.includes(c),
                    );
                    setVisible(next);
                    try {
                      localStorage.setItem(storage, JSON.stringify(next));
                    } catch {}
                  }}
                />
                {columns[k]}
              </label>
            ))}
          </div>
        </details>
      )}
      {matrix && (
        <div className="flex flex-wrap gap-2 text-xs">
          {Object.entries(data.legend).map(([k, v]) => (
            <span key={k}>
              <b
                className={cn(
                  "mr-1 rounded px-1.5 py-0.5",
                  colors[k] ?? "bg-muted",
                )}
              >
                {k}
              </b>
              {v}
            </span>
          ))}
        </div>
      )}
      {!count ? (
        <p className="p-4 text-sm text-muted-foreground">
          Tidak ada data yang cocok.
        </p>
      ) : (
        <div className="max-h-[34rem] overflow-auto rounded-md border">
          <table className="w-full whitespace-nowrap text-left text-sm [&_td]:px-3 [&_td]:py-2 [&_th]:px-3 [&_th]:py-3">
            <caption className="sr-only">{view} kehadiran</caption>
            <thead className="sticky top-0 z-20 bg-muted text-xs">
              <tr>
                <th className="sticky left-0 bg-muted">Personel</th>
                {matrix ? (
                  days.map((d) => (
                    <th key={d} className="text-center">
                      {d.slice(-2)}
                    </th>
                  ))
                ) : detail ? (
                  <>
                    {visible.map((k) => (
                      <th key={k}>{columns[k]}</th>
                    ))}
                    <th>Rincian</th>
                  </>
                ) : (
                  [
                    "Wajib",
                    "Penugasan hadir",
                    "Hari hadir",
                    "Kerja (menit)",
                    "Terlambat",
                    "Pulang awal",
                    "Izin / sakit / cuti",
                    "Alpa",
                    "Kehadiran",
                  ].map((k) => <th key={k}>{k}</th>)
                )}
              </tr>
            </thead>
            <tbody className="divide-y">
              {detail
                ? entries.slice(start, start + 20).map(({ e, i }) => (
                    <tr key={i}>
                      <td className="sticky left-0 bg-card">
                        {people.get(e.person)?.name}
                        <small className="block">
                          {people.get(e.person)?.number}
                        </small>
                      </td>
                      {visible.map((k) => (
                        <td key={k}>{value(e, k, data)}</td>
                      ))}
                      <td>
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => setFocus([i])}
                        >
                          Buka
                        </Button>
                      </td>
                    </tr>
                  ))
                : found.slice(start, start + 20).map((p) => (
                    <tr key={p.id}>
                      <td className="sticky left-0 z-10 max-w-44 truncate bg-card font-medium">
                        {p.name}
                        <small className="block font-normal text-muted-foreground">
                          {p.number}
                        </small>
                      </td>
                      {matrix ? (
                        days.map((d) => {
                          const indexes = p.cells[d] ?? [];
                          const codes = indexes.map(
                            (i) => data.entries[i].code,
                          );
                          return (
                            <td key={d} className="text-center">
                              {indexes.length ? (
                                <button
                                  aria-label={
                                    p.name +
                                    " " +
                                    labelDate(d) +
                                    " " +
                                    codes.join(" ")
                                  }
                                  onClick={() => setFocus(indexes)}
                                  className={cn(
                                    "min-w-8 rounded-md p-1 font-semibold hover:ring-2",
                                    colors[codes[0]] ?? "bg-muted",
                                  )}
                                >
                                  {codes.join("/")}
                                </button>
                              ) : (
                                "—"
                              )}
                            </td>
                          );
                        })
                      ) : (
                        <>
                          <td>{p.expected ?? "—"}</td>
                          <td>{p.present}</td>
                          <td>{p.worked_days ?? "—"}</td>
                          <td>{p.work_minutes ?? "—"}</td>
                          <td>
                            {p.late}
                            {p.repeated ? " · Berulang" : ""}
                          </td>
                          <td>{p.early}</td>
                          <td>{p.leave}</td>
                          <td>{p.absent}</td>
                          <td>{rate(p.rate)}</td>
                        </>
                      )}
                    </tr>
                  ))}
            </tbody>
          </table>
        </div>
      )}
      {count > 20 && (
        <div className="flex items-center justify-end gap-2 text-sm">
          <Button
            disabled={!page}
            variant="outline"
            onClick={() => setPage(page - 1)}
          >
            Sebelumnya
          </Button>
          {page + 1} / {Math.ceil(count / 20)}
          <Button
            disabled={start + 20 >= count}
            variant="outline"
            onClick={() => setPage(page + 1)}
          >
            Berikutnya
          </Button>
        </div>
      )}
      <Dialog
        open={!!first}
        onOpenChange={(open) => {
          if (!open) setFocus([]);
        }}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>
              {selected?.name} · {selected?.number}
            </DialogTitle>
            <DialogDescription>
              {[
                selected?.organization,
                selected?.division,
                selected?.position,
                selected?.service,
              ]
                .filter(Boolean)
                .join(" · ")}
            </DialogDescription>
          </DialogHeader>
          {focus.map((i) => (
            <dl
              key={i}
              className="grid grid-cols-2 gap-2 border-t pt-3 text-sm"
            >
              {keys.map((k) => (
                <div key={k}>
                  <dt className="text-xs text-muted-foreground">
                    {columns[k]}
                  </dt>
                  <dd>{value(data.entries[i], k, data)}</dd>
                </div>
              ))}
            </dl>
          ))}
        </DialogContent>
      </Dialog>
    </section>
  );
}
