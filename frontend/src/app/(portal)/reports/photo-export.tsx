"use client";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogTitle,
  DialogHeader,
  DialogTrigger,
  DialogDescription,
} from "@/components/ui/dialog";
import { api, apiDownload } from "@/lib/api/client";
import { stepUp } from "@/lib/auth/passkeys";
import { periodRange } from "./personnel-export";
import { useReportScope } from "./shared";

type Contract = {
  id: string;
  client: string;
  name: string;
  line: string;
  ref: string | null;
  enabled: boolean;
};
type Options = { manage: boolean; final: boolean; contracts: Contract[] };
type Preview = {
  token: string;
  people: number;
  duties: number;
  photos: number;
  missing: number;
  excluded: string[];
};
type Job = {
  client: string;
  end: string;
  id: string;
  creator: string;
  created: string;
  start: string;
  service: string;
  state: string;
  progress: number;
  expires: string | null;
  parts: number[];
  downloads: { at: string; part: number }[];
  failures: string[];
  final: boolean;
};
const base = "reports/photos";
const states: Record<string, string> = {
  queued: "Antrean",
  processing: "Diproses",
  confirm: "Perlu konfirmasi",
  ready: "Siap diunduh",
  failed: "Gagal",
  cancelled: "Dibatalkan",
  expired: "Kedaluwarsa",
};
const input = "block mt-1 w-full rounded-md border bg-background px-3 py-2";
export function PhotoExport({
  office,
  anchor,
}: {
  office: string;
  anchor: string;
}) {
  const scope = useReportScope();
  const [client, setClient] = useState(""),
    [service, setService] = useState("all"),
    [date, setDate] = useState(anchor);
  const [weekly, setWeekly] = useState(false),
    [final, setFinal] = useState(false);
  const [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const options = useQuery({
    queryKey: ["photo-options", scope, office],
    queryFn: () => api.get<Options>(base + "/options", { params: { office } }),
    retry: false,
  });
  const jobs = useQuery({
    queryKey: ["photo-history", scope, office],
    queryFn: () => api.get<Job[]>(base, { params: { office } }),
    enabled: !!options.data,
    refetchInterval: 10000,
  });
  const opts = options.data;
  if (!opts) return null;
  const customers = new Map(opts.contracts.map((c) => [c.client, c.name]));
  const selected = client || opts.contracts[0]?.client;
  const contracts = opts.contracts.filter((c) => c.client === selected);
  const [start, end] = periodRange(
    weekly ? "Mingguan" : "Bulanan",
    date || anchor,
    "9999-12-31",
  );
  const ready = jobs.data?.filter((j) => j.state === "ready").length || 0;
  async function run(fn: () => Promise<unknown>) {
    setBusy(true);
    setError("");
    try {
      await fn();
      await jobs.refetch();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Permintaan gagal");
    } finally {
      setBusy(false);
    }
  }
  async function request() {
    const payload = { office, client: selected, service, start, end, final };
    const p = await api.post<Preview>(base, payload);
    const details = [
      customers.get(selected),
      start + " — " + end,
      p.people + " personel · " + p.duties + " penugasan",
      p.photos + " foto · sekitar " + Math.ceil(p.photos * 0.05) + " MB gambar",
      p.excluded.length ? "Kontrak dikecualikan: " + p.excluded.join(", ") : "",
      p.missing ? p.missing + " bukti tidak lengkap" : "",
      "Lanjutkan ekspor dengan cakupan ini?",
    ];
    if (window.confirm(details.filter(Boolean).join("\n")))
      await api.post(base + "?confirm=" + p.token, payload);
  }
  return (
    <Dialog>
      <DialogTrigger asChild>
        <Button variant="outline">
          Rekap berfoto {ready > 0 && <span role="status">· {ready} siap</span>}
        </Button>
      </DialogTrigger>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>Rekap kehadiran berfoto</DialogTitle>
          <DialogDescription>
            Gunakan FINAL untuk penagihan. Foto memuat identitas dan koordinat
            lokasi. Kirim kata sandi melalui saluran terpisah.
          </DialogDescription>
        </DialogHeader>
        <fieldset disabled={busy} className="space-y-4 text-sm">
          <div className="grid gap-3 sm:grid-cols-2">
            <label>
              Klien
              <select
                className={input}
                value={selected}
                onChange={(e) => {
                  setClient(e.target.value);
                  setService("all");
                }}
              >
                {[...customers].map(([id, name]) => (
                  <option key={id} value={id}>
                    {name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Jenis layanan
              <select
                className={input}
                value={service}
                onChange={(e) => setService(e.target.value)}
              >
                <option value="all">Semua kategori</option>
                {[...new Set(contracts.map((c) => c.line))].map((line) => (
                  <option key={line}>{line}</option>
                ))}
              </select>
            </label>
            <label>
              Periode
              <select
                className={input}
                value={weekly ? "week" : "month"}
                onChange={(e) => setWeekly(e.target.value === "week")}
              >
                <option value="month">Bulanan</option>
                <option value="week">Mingguan</option>
              </select>
            </label>
            <label>
              Tanggal acuan
              <input
                className={input}
                id="photo-period" type="date"
                value={date}
                onChange={(e) => setDate(e.target.value)}
              />
            </label>
          </div>
          {opts.manage && (
            <details>
              <summary className="cursor-pointer">
                Izin lampiran per kontrak
              </summary>
              {contracts.map((c) => (
                <label key={c.id} className="mt-2 block">
                  <input
                    type="checkbox"
                    checked={c.enabled}
                    onChange={() => {
                      if (
                        window.confirm(
                          c.enabled
                            ? "Cabut izin lampiran berfoto?"
                            : "Pastikan kontrak dan persetujuan mencakup foto serta GPS. Aktifkan izin?",
                        )
                      )
                        void run(async () => {
                          await api.put(
                            base +
                              "/permission/" +
                              office +
                              "/" +
                              c.id +
                              "?enabled=" +
                              !c.enabled,
                          );
                          await options.refetch();
                        });
                    }}
                  />{" "}
                  {c.line} · {c.ref || c.id}
                </label>
              ))}
            </details>
          )}
          <p>
            {start} — {end}
          </p>
          {opts.final && (
            <label className="block">
              <input
                type="checkbox"
                checked={final}
                onChange={(e) => setFinal(e.target.checked)}
              />{" "}
              FINAL dari periode terkunci
            </label>
          )}
          <Button
            disabled={!selected || !date || busy}
            onClick={() => void run(request)}
          >
            Periksa dan buat {final ? "FINAL" : "DRAFT"}
          </Button>
          {error && (
            <p role="alert" className="text-destructive">
              {error}
            </p>
          )}
          <h3 className="border-t pt-4 font-semibold">Riwayat ekspor saya</h3>
          {jobs.isError && <p role="alert">Riwayat gagal dimuat.</p>}
          {jobs.data?.map((j) => (
            <article key={j.id} className="space-y-2 rounded-md border p-3">
              <b>
                {customers.get(j.client)} · {j.final ? "FINAL" : "DRAFT"} · {j.start} — {j.end} · {j.service} ·{" "}
                {states[j.state]} {j.state === "processing" && j.progress + "%"}
              </b>
              <p>
                {j.creator} · {new Date(j.created).toLocaleString("id-ID")}
              </p>
              {j.state === "ready" && j.expires && (
                <p>
                  Berlaku hingga {new Date(j.expires).toLocaleString("id-ID")}
                </p>
              )}
              {j.state === "expired" && customers.has(j.client) && (
                <Button variant="outline" size="sm" onClick={()=> {
                  setClient(j.client); setDate(j.start); setService(j.service);
                  setFinal(j.final); setWeekly(Date.parse(j.end)-Date.parse(j.start)===6*86400000);
                  document.getElementById("photo-period")?.focus();
                }}>Siapkan ulang</Button>
              )}
              {j.failures.length > 0 && (
                <details>
                  <summary>{j.failures.length} foto gagal dimuat</summary>
                  <div className="max-h-40 overflow-auto">
                    {j.failures.map((f, i) => (
                      <p key={i}>{f}</p>
                    ))}
                  </div>
                </details>
              )}
              {j.state === "ready" &&
                j.parts.map((size, i) => {
                  const path = base + "/" + j.id + "/parts/" + i;
                  return (
                    <div key={i} className="flex flex-wrap gap-2">
                      <Button
                        size="sm"
                        onClick={() =>
                          void run(() =>
                            apiDownload(
                              path,
                              {},
                              "Rekap-" + j.id + "-" + (i + 1) + ".zip",
                            ),
                          )
                        }
                      >
                        ZIP {i + 1} · {(size / 1e6).toFixed(1)} MB
                      </Button>
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() =>
                          void run(async () => {
                            await stepUp(true);
                            window.alert(
                              "Kata sandi ZIP " +
                                (i + 1) +
                                "\n" +
                                (await api.post<string>(path)),
                            );
                          })
                        }
                      >
                        Lihat Password
                      </Button>
                    </div>
                  );
                })}
              {j.downloads.length > 0 && (
                <details>
                  <summary>Riwayat unduhan ({j.downloads.length})</summary>
                  {j.downloads.map((d) => (
                    <p key={d.at}>
                      ZIP {d.part} · {new Date(d.at).toLocaleString("id-ID")}
                    </p>
                  ))}
                </details>
              )}
              {Object.entries({
                cancel: "Batalkan",
                retry: "Coba lagi",
                accept: "Lanjutkan tanpa foto yang gagal",
              })
                .filter(
                  ([k]) =>
                    j.state === "confirm" ||
                    (k === "cancel" &&
                      ["processing", "queued"].includes(j.state)) ||
                    (k === "retry" && j.state === "failed"),
                )
                .map(([k, label]) => (
                  <Button
                    key={k}
                    variant="outline"
                    size="sm"
                    onClick={() => {
                      if (
                        k !== "accept" ||
                        window.confirm("Terima kekurangan bukti dan lanjutkan?")
                      )
                        void run(() => api.post(base + "/" + j.id + "/" + k));
                    }}
                  >
                    {label}
                  </Button>
                ))}
            </article>
          ))}
        </fieldset>
      </DialogContent>
    </Dialog>
  );
}
