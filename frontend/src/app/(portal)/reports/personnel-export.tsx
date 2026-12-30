"use client";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, Users } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogTrigger,
  DialogTitle,
  DialogDescription,
  DialogContent,
  DialogHeader,
  DialogFooter,
  DialogClose,
} from "@/components/ui/dialog";
import { api, apiDownload, saveBlob } from "@/lib/api/client";
import { DEFAULT_TIMEZONE, localDateIn } from "@/lib/timezone";
import { useReportScope } from "./shared";
import type { RekapFilters } from "./rekap-view";

type Person = {
  id: string;
  name: string;
  number: string;
  organization: string;
};
type Job = {
  id: string;
  start: string;
  end: string;
  kind: string;
  state: string;
};
type Preview = {
  count: number;
  present: number;
  late: number;
  absent: number;
  expected: number;
  kind: string;
};
const periods = ["Harian", "Mingguan", "Bulanan", "Kustom"] as const;
type Period = (typeof periods)[number];
const base = "reports/files/personnel";
const day = 86400000;
const iso = (ms: number) => new Date(ms).toISOString().slice(0, 10);

export function periodRange(
  mode: Period,
  anchor: string,
  today: string,
  step = 0,
) {
  const date = new Date(anchor);
  let first = +date + step * day,
    last = first;
  if (mode === "Mingguan") {
    first = +date + (7 * step - ((date.getUTCDay() + 6) % 7)) * day;
    last = first + 6 * day;
  } else if (mode === "Bulanan") {
    first = Date.UTC(date.getUTCFullYear(), date.getUTCMonth() + step, 1);
    last = Date.UTC(date.getUTCFullYear(), date.getUTCMonth() + step + 1, 0);
  }
  return [iso(first), iso(Math.min(last, Date.parse(today)))];
}

export function PersonnelExport({ filters }: { filters: RekapFilters }) {
  return (
    <Dialog>
      <DialogTrigger asChild>
        <Button variant="outline">
          <Users />
          Ekspor per Personel
        </Button>
      </DialogTrigger>
      <DialogContent className="max-w-xl">
        <ExportForm filters={filters} />
      </DialogContent>
    </Dialog>
  );
}

function ExportForm({ filters }: { filters: RekapFilters }) {
  const scope = useReportScope();
  const today = localDateIn(DEFAULT_TIMEZONE);
  const [mode, setMode] = useState<Period>("Bulanan");
  const [[from, to], setRange] = useState(() =>
    periodRange("Bulanan", today, today),
  );
  const [kind, setKind] = useState("xlsx");
  const [sign, setSign] = useState(false);
  const [ids, setIds] = useState<string[]>([]);
  const [all, setAll] = useState(false);
  const [search, setSearch] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const params = {
    organization_id: filters.organizationId || undefined,
    office_id: filters.officeId || undefined,
  };
  const options = useQuery({
    queryKey: [base, scope, params],
    queryFn: () => api.get<Person[]>(base + "/options", { params }),
  });
  const history = useQuery({
    queryKey: [base, "history", scope],
    queryFn: () => api.get<Job[]>(base + "/history"),
    refetchInterval: (q) =>
      q.state.data?.some((j) => ["queued", "processing"].includes(j.state))
        ? 5000
        : false,
  });
  const days = (Date.parse(to) - Date.parse(from)) / day + 1;
  const valid = days >= 1 && days <= 366 && to <= today;
  const body = {
    ...params,
    date_from: from,
    date_to: to,
    employee_ids: all ? undefined : ids,
    kind,
    signatures: sign && kind === "pdf",
  };
  const preview = useQuery({
    queryKey: [base, "preview", scope, body],
    enabled: valid && (all || ids.length > 0),
    retry: false,
    queryFn: ({ signal }) =>
      api.post<Preview>(base + "/preview", body, { signal }),
  });
  const summary = preview.data;
  const people = options.data ?? [];
  const matches = people.filter((p) =>
    (p.name + " " + p.number)
      .toLowerCase()
      .includes(search.trim().toLowerCase()),
  );
  const queued = days > 92;
  async function download(job?: Job) {
    setBusy(true);
    setMessage("");
    try {
      if (job)
        await apiDownload(
          "reports/files/" + job.id,
          {},
          `kehadiran-${job.start}-${job.end}.${job.kind}`,
        );
      else if (queued) {
        await api.post(base + "/export", body);
        setMessage(
          "Laporan masuk antrean. Unduh di riwayat di bawah saat siap.",
        );
        await history.refetch();
      } else if (summary) {
        const blob = await api.post<Blob>(base + "/export", body, {
          asBlob: true,
        });
        const ext = blob.type.includes("zip") ? "zip" : kind;
        saveBlob(blob, `kehadiran-${from}-${to}.${ext}`);
      }
    } catch (e) {
      setMessage(
        e instanceof Error ? e.message : "Ekspor gagal. Silakan coba lagi.",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <DialogHeader>
        <DialogTitle>Ekspor Kehadiran Personel</DialogTitle>
        <DialogDescription>
          Laporan operasional ·{" "}
          {filters.officeId ? "Lokasi terpilih" : "Semua lokasi dalam cakupan"}{" "}
          · Semua status
        </DialogDescription>
      </DialogHeader>
      <fieldset className="grid gap-2" disabled={busy}>
        <label className="flex items-center gap-2 text-sm font-medium">
          <input
            type="checkbox"
            checked={all}
            onChange={(e) => setAll(e.target.checked)}
          />
          Semua personel ({people.length})
        </label>
        {options.error && <p role="alert">{options.error.message}</p>}
        {!all && (
          <>
            <input
              type="search"
              aria-label="Cari nama atau NIK"
              placeholder="Cari nama atau NIK"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="rounded-md border bg-background px-3 py-2 text-sm"
            />
            <div className="max-h-36 overflow-y-auto rounded-md border p-1">
              {matches.map((p) => (
                <label
                  className="flex cursor-pointer items-center gap-2 rounded p-2 text-sm hover:bg-muted"
                  key={p.id}
                >
                  <input
                    type="checkbox"
                    checked={ids.includes(p.id)}
                    onChange={(e) =>
                      setIds(
                        e.target.checked
                          ? [...ids, p.id]
                          : ids.filter((id) => id !== p.id),
                      )
                    }
                  />
                  {p.name} · {p.number} · {p.organization}
                </label>
              ))}
              {!matches.length && (
                <p className="p-2 text-sm">
                  {options.isPending ? "Memuat…" : "Tidak ada personel"}
                </p>
              )}
            </div>
            {!!ids.length && (
              <p className="text-sm text-muted-foreground">
                {people
                  .filter((p) => ids.includes(p.id))
                  .map((p) => p.name + " (" + p.number + ")")
                  .join(", ")}
              </p>
            )}
          </>
        )}
        <div className="mt-2 flex flex-wrap gap-1">
          {periods.map((m) => (
            <Button
              key={m}
              size="sm"
              aria-pressed={mode === m}
              variant={mode === m ? "default" : "outline"}
              onClick={() => {
                setMode(m);
                if (m !== "Kustom") setRange(periodRange(m, today, today));
              }}
            >
              {m}
            </Button>
          ))}
        </div>
        <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
          {mode === "Kustom" ? (
            ["Mulai", "Sampai"].map((label, i) => (
              <label key={label}>
                {label}{" "}
                <input
                  className="rounded border bg-background p-2"
                  type="date"
                  max={today}
                  value={i ? to : from}
                  onChange={(e) =>
                    setRange(i ? [from, e.target.value] : [e.target.value, to])
                  }
                />
              </label>
            ))
          ) : (
            <>
              <Button
                size="icon"
                variant="outline"
                aria-label="Periode sebelumnya"
                onClick={() => setRange(periodRange(mode, from, today, -1))}
              >
                <ChevronLeft />
              </Button>
              <span>
                {from}
                {from !== to && " – " + to}
              </span>
              <Button
                size="icon"
                variant="outline"
                aria-label="Periode berikutnya"
                disabled={to >= today}
                onClick={() => setRange(periodRange(mode, from, today, 1))}
              >
                <ChevronRight />
              </Button>
            </>
          )}
        </div>
        <div className="flex gap-4 py-2 text-sm">
          {["xlsx", "pdf", "csv"].map((k) => (
            <label className="flex items-center gap-2" key={k}>
              <input
                type="radio"
                name="format"
                checked={kind === k}
                onChange={() => setKind(k)}
              />
              {k === "xlsx" ? "Excel" : k.toUpperCase()}
            </label>
          ))}
        </div>
        {kind === "pdf" && (
          <label className="text-sm">
            <input
              type="checkbox"
              checked={sign}
              onChange={(e) => setSign(e.target.checked)}
            />{" "}
            Ruang tanda tangan
          </label>
        )}
      </fieldset>
      <div aria-live="polite" className="rounded-md bg-muted p-3 text-sm">
        {!valid ? (
          "Pilih 1–366 hari hingga hari ini."
        ) : preview.error ? (
          preview.error.message
        ) : summary ? (
          <>
            <strong>
              {summary.count} personel · {days} hari ·{" "}
              {summary.kind.toUpperCase()}
            </strong>
            <p>
              Wajib {summary.expected} · Hadir {summary.present} · Terlambat{" "}
              {summary.late} · Alpa {summary.absent}
            </p>
          </>
        ) : preview.isFetching ? (
          "Menghitung…"
        ) : (
          "Pilih personel untuk melihat ringkasan."
        )}
        {message && <p role="status">{message}</p>}
      </div>
      <DialogFooter>
        <DialogClose asChild>
          <Button variant="outline">Tutup</Button>
        </DialogClose>
        <Button
          disabled={busy || !valid || !summary || !!preview.error}
          onClick={() => void download()}
        >
          {busy
            ? "Memproses…"
            : queued
              ? "Masukkan ke antrean"
              : "Unduh Laporan"}
        </Button>
      </DialogFooter>
      {history.error && <p role="alert">{history.error.message}</p>}
      {!!history.data?.length && (
        <details open={queued}>
          <summary className="cursor-pointer text-sm font-medium">
            Riwayat unduhan · tersedia 24 jam
          </summary>
          {history.data.map((j) => (
            <div
              className="flex items-center justify-between py-1 text-xs"
              key={j.id}
            >
              {j.start} – {j.end} · {j.kind.toUpperCase()}{" "}
              {j.state === "ready" ? (
                <Button
                  size="sm"
                  variant="outline"
                  disabled={busy}
                  onClick={() => void download(j)}
                >
                  Unduh
                </Button>
              ) : (
                (
                  {
                    queued: "Antrean",
                    processing: "Diproses",
                    expired: "Kedaluwarsa",
                    failed: "Gagal",
                  } as Record<string, string>
                )[j.state]
              )}
            </div>
          ))}
        </details>
      )}
    </>
  );
}
