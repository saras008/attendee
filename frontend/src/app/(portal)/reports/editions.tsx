"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { api, apiDownload } from "@/lib/api/client";
import { Discrepancies, type Discrepancy } from "./discrepancies";
import { PeriodClosing } from "./period-closing";
import { useReportScope } from "./shared";

const states: Record<string, string> = {
  draft: "Draf",
  validated: "Tervalidasi",
  submitted: "Diajukan",
  reviewed: "Diperiksa",
  approved: "Disetujui",
  locked: "Terkunci",
  published: "Diterbitkan",
  archived: "Arsip",
  cancelled: "Dibatalkan",
  queued: "Dalam antrean",
  processing: "Diproses",
  ready: "Siap diunduh",
  expired: "Kedaluwarsa",
  failed: "Gagal",
};
const verbs: Record<string, string> = {
  create: "Buat draf",
  validate: "Validasi",
  submit: "Ajukan",
  review: "Periksa",
  approve: "Setujui",
  lock: "Kunci",
  publish: "Terbitkan",
  return: "Kembalikan",
  reopen: "Buka revisi",
  cancel: "Batalkan draf",
};
type Edition = {
  id: string;
  number: string;
  state: string;
  payroll: boolean;
  start: string;
  end: string;
  version: number;
  export: boolean;
  actions: string[];
  history: { at: string; name: string; action: string; note: string }[];
};
type List = {
  items: Edition[];
  create: boolean;
  export: boolean;
  payroll: boolean;
};
type Job = {
  id: string;
  edition_id: string | null;
  start: string;
  end: string;
  kind: string;
  state: string;
  expires: string | null;
  created: string;
  source_state: string | null;
};
const field = "rounded-lg border bg-background px-3 py-2 text-sm min-w-0";
const time = (v: string) =>
  new Date(v).toLocaleString("id-ID", {
    dateStyle: "medium",
    timeStyle: "short",
  });
const day = (v: string) => v.split("-").reverse().join("/");
function Checks({ doc, office }: { doc: Edition; office: string }) {
  const scope = useReportScope();
  const check = useQuery({
    queryKey: ["reports", scope, "checks", doc.id, doc.version],
    queryFn: () =>
      api.get<{
        blockers: string[];
        warnings: string[];
        discrepancies?: Discrepancy[];
        historical_without_detail?: boolean;
        summary: { total_present: number; expected: number };
      }>("reports/editions/" + doc.id + "/checks"),
  });
  if (!check.data)
    return (
      <p role="status">
        {check.isError ? "Pemeriksaan gagal." : "Memeriksa data…"}
      </p>
    );
  const { warnings, blockers, summary } = check.data;
  return (
    <div className="space-y-1 rounded-lg bg-muted/60 p-3 text-sm">
      <p>
        {summary.total_present} hadir · {summary.expected} kewajiban ·{" "}
        {blockers.length} penghambat
      </p>
      <Button size="sm" variant="outline" disabled={check.isFetching} onClick={()=>void check.refetch()}>Periksa ulang</Button>
      {check.isError && <p role="alert">Pemeriksaan gagal. Hasil sebelumnya mungkin sudah berubah.</p>}
      {check.data.historical_without_detail && <p>Versi lama ini belum menyimpan rincian selisih.</p>}
      <Discrepancies items={check.data.discrepancies ?? []} office={office} />
      {!check.data.discrepancies?.length && blockers.map((x) => (
        <p key={x} className="text-destructive">
          {x}
        </p>
      ))}
      {warnings.map((x) => (
        <p key={x} className="text-amber-700">
          {x}
        </p>
      ))}
      <div className="flex flex-wrap gap-3">
        <a
          className="text-primary underline"
          href={
            "/reports?" +
            new URLSearchParams({
              mode: "rekap",
              office_id: office,
              date_from: doc.start,
              date_to: doc.end,
            })
          }
        >
          Tinjau rekap periode ini
        </a>
        <button
          type="button"
          className="text-primary"
          onClick={() => check.refetch()}
        >
          Periksa ulang
        </button>
      </div>
    </div>
  );
}

export function Editions({
  office,
  from,
  to,
}: {
  office: string;
  from: string;
  to: string;
}) {
  const scope = useReportScope();
  const cache = useQueryClient();
  const [start, setStart] = useState(from);
  const [end, setEnd] = useState(to);
  const [payroll, setPayroll] = useState(false);
  const [note, setNote] = useState("");
  const [selected, setSelected] = useState("");
  const [confirm, setConfirm] = useState("");
  const [message, setMessage] = useState("");
  const params = { office_id: office };
  const list = useQuery({
    queryKey: ["reports", scope, "editions", office],
    enabled: !!office,
    queryFn: () => api.get<List>("reports/editions", { params }),
  });
  const files = useQuery({
    queryKey: ["reports", scope, "files", office],
    enabled: !!office && !!list.data?.export,
    queryFn: () => api.get<Job[]>("reports/files", { params }),
    refetchInterval: (q) =>
      q.state.data?.some((j) => ["queued", "processing"].includes(j.state))
        ? 2500
        : false,
  });
  const doc =
    list.data?.items.find((d) => d.id === selected) ?? list.data?.items[0];
  const send = useMutation({
    mutationFn: async ({
      action,
      kind,
      id,
    }: {
      action: string;
      kind?: string;
      id?: string;
    }) => {
      const period = { office_id: office, date_from: start, date_to: end };
      if (action === "download") {
        await apiDownload(
          "reports/files/" + id,
          {},
          "laporan-" + id + "." + kind,
        );
        return "Unduhan dimulai.";
      }
      if (action === "export") {
        await api.post(
          "reports/files",
          id
            ? { office_id: office, edition_id: id, kind }
            : { ...period, kind },
        );
        return "Permintaan masuk antrean unduhan.";
      }
      const result = await api.post<Edition>(
        "reports/editions" + (action === "create" ? "" : "/" + doc?.id),
        action === "create"
          ? { ...period, payroll }
          : { action, note, version: doc?.version },
      );
      setSelected(result.id);
      setNote("");
      setConfirm("");
      return result.number + " · " + states[result.state];
    },
    onMutate: () => setMessage(""),
    onSuccess: async (text) => {
      setMessage(text);
      await cache.invalidateQueries({ queryKey: ["reports", scope] });
    },
  });
  const busy = send.isPending;
  if (!office)
    return (
      <p className="rounded-lg border p-4 text-sm">
        Pilih satu lokasi operasional pada filter di atas untuk membuka dokumen
        resmi dan riwayat unduhan.
      </p>
    );
  if (!list.data)
    return (
      <p role="status">
        {list.isError
          ? "Riwayat tidak dapat dimuat. Periksa akses lokasi."
          : "Memuat dokumen…"}
      </p>
    );
  const rights = list.data;
  const valid = !!start && !!end && start <= end;
  const queue = (kind: string, id?: string) => (
    <Button
      key={kind}
      type="button"
      variant="outline"
      size="sm"
      disabled={busy || (!id && !valid)}
      onClick={() => send.mutate({ action: "export", kind, id })}
    >
      {id ? "Buat " : "Antrekan "}
      {kind.toUpperCase()}
    </Button>
  );
  return (
    <div className="space-y-4 text-sm">
      {(rights.create || rights.export) && (
        <section className="space-y-3 rounded-xl border bg-card p-4">
          <h2 className="font-semibold">Periode dokumen dan ekspor</h2>
          <p className="text-muted-foreground">
            Seluruh status di lokasi terpilih. Draf hingga 92 hari, ekspor
            operasional hingga 366 hari.
          </p>
          <div className="flex flex-wrap items-end gap-3">
            <label className="grid gap-1">
              Mulai dokumen
              <input
                className={field}
                type="date"
                value={start}
                onChange={(e) => setStart(e.target.value)}
              />
            </label>
            <label className="grid gap-1">
              Akhir dokumen
              <input
                className={field}
                type="date"
                value={end}
                onChange={(e) => setEnd(e.target.value)}
              />
            </label>
            {rights.create && (
              <>
                {rights.payroll && (
                  <label className="flex items-center gap-2 py-2">
                    <input
                      type="checkbox"
                      checked={payroll}
                      onChange={(e) => setPayroll(e.target.checked)}
                    />
                    Draf payroll lokasi
                  </label>
                )}
                <Button
                  disabled={busy || !valid}
                  onClick={() => send.mutate({ action: "create" })}
                >
                  Buat draf
                </Button>
              </>
            )}
            {rights.export && (
              <>
                {queue("xlsx")}
                {queue("csv")}
              </>
            )}
          </div>
        </section>
      )}
      {rights.payroll && <PeriodClosing key={office} office={office} start={start} end={end} />}
      {send.error && (
        <p className="text-destructive" role="alert">
          {send.error.message}
        </p>
      )}
      {message && (
        <p role="status" className="text-primary">
          {message}
        </p>
      )}
      <section className="grid gap-4 lg:grid-cols-[minmax(220px,1fr)_2fr]">
        <div className="min-w-0 rounded-xl border bg-card p-4">
          <h2 className="mb-3 font-semibold">Riwayat dokumen</h2>
          {!doc && <p>Belum ada dokumen.</p>}
          <div className="max-h-96 space-y-1 overflow-auto">
            {rights.items.map((d) => (
              <button
                type="button"
                key={d.id}
                aria-pressed={d.id === doc?.id}
                className="w-full rounded-lg p-3 text-left hover:bg-muted aria-pressed:bg-primary/10"
                onClick={() => {
                  setSelected(d.id);
                  setConfirm("");
                  setNote("");
                  send.reset();
                  setMessage("");
                }}
              >
                <strong>
                  {d.payroll ? "Payroll" : "Kehadiran"} · {states[d.state]}
                </strong>
                <div className="text-xs">
                  {day(d.start)} – {day(d.end)}
                </div>
                <div className="break-all text-xs text-muted-foreground">
                  {d.number}
                </div>
              </button>
            ))}
          </div>
        </div>
        {doc && (
          <div className="min-w-0 space-y-4 rounded-xl border bg-card p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="break-all font-semibold">{doc.number}</h2>
              <span className="rounded-full bg-muted px-3 py-1 font-medium">
                {states[doc.state]}
              </span>
            </div>
            {doc.export && <Checks doc={doc} office={office} />}
            <ol className="space-y-2 border-l pl-4">
              {doc.history.map((e, i) => (
                <li key={i} className="break-words">
                  <strong>{verbs[e.action]}</strong> · {e.name}
                  <span className="block text-xs text-muted-foreground">
                    {time(e.at)}
                  </span>
                  {e.note}
                </li>
              ))}
            </ol>
            {doc.actions.length > 0 && (
              <div className="space-y-2">
                <textarea
                  className={field + " w-full"}
                  placeholder="Catatan tindakan atau alasan revisi"
                  aria-label="Catatan tindakan"
                  value={note}
                  maxLength={350}
                  onChange={(e) => setNote(e.target.value)}
                />
                {confirm ? (
                  <div className="space-y-2 rounded-lg border p-3">
                    <p>
                      {verbs[confirm]} dokumen {doc.number}?{" "}
                      {["return", "reopen", "cancel"].includes(confirm)
                        ? "Alasan wajib diisi."
                        : ""}
                    </p>
                    <div className="flex flex-wrap gap-2">
                      <Button
                        disabled={
                          busy ||
                          (["return", "reopen", "cancel"].includes(confirm) &&
                            !note.trim())
                        }
                        onClick={() => send.mutate({ action: confirm })}
                      >
                        Konfirmasi {verbs[confirm].toLowerCase()}
                      </Button>
                      <Button variant="outline" onClick={() => setConfirm("")}>
                        Batal
                      </Button>
                    </div>
                  </div>
                ) : (
                  <div className="flex flex-wrap gap-2">
                    {doc.actions.map((a) => (
                      <Button
                        key={a}
                        disabled={busy}
                        variant={
                          ["return", "cancel"].includes(a)
                            ? "outline"
                            : "default"
                        }
                        onClick={() => setConfirm(a)}
                      >
                        {verbs[a]}
                      </Button>
                    ))}
                  </div>
                )}
              </div>
            )}
            {doc.export && (
              <div className="flex flex-wrap gap-2 border-t pt-3">
                {queue("pdf", doc.id)}
                {queue("xlsx", doc.id)}
              </div>
            )}
          </div>
        )}
      </section>
      {rights.export && (
        <section className="space-y-3 rounded-xl border bg-card p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-semibold">Unduhan saya</h2>
            <Button variant="outline" size="sm" onClick={() => files.refetch()}>
              Perbarui antrean
            </Button>
          </div>
          <p className="text-muted-foreground">
            Berkas tersedia 24 jam setelah siap. Waktu mengikuti perangkat Anda.
          </p>
          {files.isError && <p role="alert">Antrean tidak dapat dimuat.</p>}
          {files.data?.length === 0 && <p>Belum ada permintaan.</p>}
          {files.data?.map((j) => (
            <div
              key={j.id}
              className="flex flex-wrap items-center justify-between gap-2 border-t pt-3"
            >
              <div className="min-w-0 break-words">
                <strong>
                  {j.kind.toUpperCase()} · {day(j.start)} – {day(j.end)}
                </strong>
                <p>
                  {rights.items.find((d) => d.id === j.edition_id)?.number ??
                    "Rekap operasional"}{" "}
                  · {states[j.state]}
                </p>
                <p className="text-xs text-muted-foreground">
                  Diminta {time(j.created)}{" "}
                  {j.expires && " · Batas " + time(j.expires)}
                </p>
              </div>
              {j.state === "ready" && (
                <Button
                  size="sm"
                  disabled={busy}
                  onClick={() =>
                    send.mutate({ action: "download", id: j.id, kind: j.kind })
                  }
                >
                  Unduh {j.kind.toUpperCase()}
                </Button>
              )}
            </div>
          ))}
        </section>
      )}
    </div>
  );
}
