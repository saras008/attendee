"use client";
import { Suspense, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useSearchParams } from "next/navigation";
import { Archive, Download, ShieldCheck, History, Search } from "lucide-react";
import { Button } from "@/components/ui/button";
import { api, apiDownload } from "@/lib/api/client";
import { stepUp } from "@/lib/auth/passkeys";
import { useSession } from "@/hooks/use-session";

const base = "reports/backups";
const labels: Record<string, string> = {
  attendance: "Absensi masuk dan pulang",
  patrol: "Patroli",
  cleaning: "Cleaning sebelum dan sesudah",
  issue: "Temuan dan laporan masalah",
};
const categories = Object.keys(labels);
const states: Record<string, string> = {
  ready: "Selesai",
  partial: "Selesai sebagian",
  processing: "Memproses",
  queued: "Mengantre",
  confirm: "Perlu konfirmasi",
  failed: "Gagal",
  cancelled: "Dibatalkan",
  expired: "Kedaluwarsa",
  deleted: "Dihapus",
};
type Site = {
  org: string;
  organization: string;
  client: string;
  customer: string;
  office: string;
  site: string;
};
type Selection = {
  organization: string;
  client: string;
  office: string | null;
  start: string;
  end: string;
  categories: string[];
};
type Summary = {
  client: string;
  site: string;
  count: number;
  size: number;
  expired: number;
  ambiguous: boolean;
  stats: Record<string, { size: number; count: number }>;
  part_bytes: number;
};
type Job = {
  id: string;
  created: string;
  selection: Selection;
  summary: Summary;
  state: string;
  progress: number;
  expires: string | null;
  failures: number;
  parts: { name: string; size: number }[];
};
const input =
  "mt-1 w-full min-w-0 rounded-md border bg-background px-3 py-2 font-normal";
const card =
  "min-w-0 space-y-4 rounded-xl border bg-background p-4 shadow-sm sm:p-6";
function day(offset = 0) {
  const d = new Date();
  d.setDate(d.getDate() + offset);
  return [
    d.getFullYear(),
    String(d.getMonth() + 1).padStart(2, "0"),
    String(d.getDate()).padStart(2, "0"),
  ].join("-");
}
function size(n: number) {
  return n < 1000000
    ? Math.ceil(n / 1000) + " KB"
    : (n / 1000000).toLocaleString("id-ID", { maximumFractionDigits: 2 }) +
        " MB";
}
function stamp(value: string) {
  return new Date(value).toLocaleString("id-ID");
}
function BackupPage() {
  const { session } = useSession();
  const [history, setHistory] = useState(
    useSearchParams().get("tab") === "history",
  );
  const [filter, setFilter] = useState<Selection>(() => ({
    organization: "",
    client: "",
    office: null,
    start: day(-1),
    end: day(-1),
    categories,
  }));
  const [preview, setPreview] = useState<(Summary & { token: string }) | null>(
    null,
  );
  const [busy, setBusy] = useState(false),
    [consent, setConsent] = useState(false);
  const [error, setError] = useState(""),
    [message, setMessage] = useState("");
  const user = session?.permissions.user_id;
  const enabled = !!session?.permissions.permissions["reports.photo_backup"];
  const options = useQuery({
    queryKey: ["backup-options", user],
    queryFn: () => api.get<{ days: number; sites: Site[] }>(base + "/options"),
    enabled,
    retry: false,
  });
  const jobs = useQuery({
    queryKey: ["backup-history", user],
    queryFn: () => api.get<Job[]>(base),
    enabled,
    refetchInterval: history ? 5000 : 30000,
    retry: false,
  });
  const sites = options.data?.sites ?? [];
  const limit = options.data?.days ?? 7;
  const duration =
    (Date.parse(filter.end) - Date.parse(filter.start)) / 86400000 + 1;
  const valid =
    filter.organization &&
    filter.client &&
    duration >= 1 &&
    duration <= limit &&
    filter.categories.length > 0;
  const change = (patch: Partial<Selection>) => {
    setFilter({ ...filter, ...patch });
    setPreview(null);
    setConsent(false);
    setError("");
    setMessage("");
  };
  async function run(fn: () => Promise<unknown>) {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await fn();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Permintaan gagal");
    } finally {
      setBusy(false);
    }
  }
  async function create() {
    if (!preview || !consent) return;
    const res = await api.post<{ reused: boolean }>(base, filter, {
      params: { token: preview.token, confirmed: true },
    });
    setMessage(
      res.reused
        ? "Backup yang sama masih tersedia."
        : "Backup masuk antrean. Anda dapat meninggalkan halaman ini.",
    );
    setConsent(false);
    setPreview(null);
    setHistory(true);
    await jobs.refetch();
  }
  async function action(j: Job, verb: string) {
    if (
      verb === "delete" &&
      !window.confirm(
        "Hapus hasil backup sementara beserta kata sandinya? Foto sumber dan berkas yang sudah diunduh tidak akan berubah.",
      )
    )
      return;
    await api.post(base + "/" + j.id + "/actions/" + verb);
    await jobs.refetch();
  }
  async function reveal(j: Job, index?: number) {
    await stepUp(true);
    const passwords = await api.post<Record<string, string>>(
      base + "/" + j.id + "/passwords",
      undefined,
      index === undefined ? {} : { params: { index } },
    );
    const text = Object.entries(passwords)
      .map(([name, pass]) => name + "  " + pass)
      .join("\n");
    if (
      index === undefined ||
      window.confirm(text + "\n\nSalin kata sandi ke papan klip?")
    ) {
      await navigator.clipboard.writeText(
        index === undefined ? text : Object.values(passwords)[0],
      );
      setMessage(
        "Kata sandi disalin. Simpan terpisah di pengelola kata sandi organisasi.",
      );
    }
  }
  if (!enabled) return <p>Akses Backup Foto memerlukan izin khusus.</p>;
  const ready = jobs.data?.filter(
    (j) => j.parts.length || j.state === "confirm",
  ).length;
  return (
    <div className="mx-auto max-w-6xl space-y-5 text-sm">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight">Backup Foto</h1>
        <p className="mt-1 text-muted-foreground">
          Unduh salinan foto operasional untuk arsip internal organisasi.
        </p>
      </header>
      <div className="flex flex-wrap gap-2 border-b pb-3">
        <Button
          variant={history ? "ghost" : "default"}
          onClick={() => setHistory(false)}
        >
          <Archive />
          Buat Backup
        </Button>
        <Button
          variant={history ? "default" : "ghost"}
          onClick={() => setHistory(true)}
        >
          <History />
          Riwayat Backup {ready ? "(" + ready + ")" : ""}
        </Button>
      </div>
      {error || options.error || jobs.error ? (
        <p
          role="alert"
          className="rounded-lg border border-red-300 p-3 text-red-700"
        >
          {error || options.error?.message || jobs.error?.message}
        </p>
      ) : null}
      {message && (
        <p role="status" className="rounded-lg bg-muted p-3">
          {message}
        </p>
      )}
      {busy && <p role="status">Memproses permintaan…</p>}
      {!history ? (
        <div className="grid items-start gap-5 lg:grid-cols-[1.3fr_1fr]">
          <fieldset disabled={busy} className={card}>
            <h2 className="text-lg font-semibold">Filter backup</h2>
            {options.isSuccess && !sites.length && (
              <p>Tidak ada lokasi dengan kontrak aktif dalam cakupan Anda.</p>
            )}
            <label className="block">
              Organisasi
              <select
                className={input}
                value={filter.organization}
                onChange={(e) =>
                  change({
                    organization: e.target.value,
                    client: "",
                    office: null,
                  })
                }
              >
                <option value="">Pilih organisasi</option>
                {Array.from(
                  new Map(sites.map((s) => [s.org, s.organization])),
                  ([id, name]) => (
                    <option key={id} value={id}>
                      {name}
                    </option>
                  ),
                )}
              </select>
            </label>
            <div className="grid gap-4 sm:grid-cols-2">
              <label>
                Klien
                <select
                  className={input}
                  disabled={!filter.organization}
                  value={filter.client}
                  onChange={(e) =>
                    change({ client: e.target.value, office: null })
                  }
                >
                  <option value="">Pilih klien</option>
                  {Array.from(
                    new Map(
                      sites
                        .filter((s) => s.org === filter.organization)
                        .map((s) => [s.client, s.customer]),
                    ),
                    ([id, name]) => (
                      <option key={id} value={id}>
                        {name}
                      </option>
                    ),
                  )}
                </select>
              </label>
              <label>
                Lokasi operasional
                <select
                  className={input}
                  disabled={!filter.client}
                  value={filter.office ?? ""}
                  onChange={(e) => change({ office: e.target.value || null })}
                >
                  <option value="">Semua lokasi</option>
                  {sites
                    .filter((s) => s.client === filter.client)
                    .map((s) => (
                      <option key={s.office} value={s.office}>
                        {s.site}
                      </option>
                    ))}
                </select>
              </label>
            </div>
            <div className="flex flex-wrap gap-2">
              {["Hari ini", "Kemarin", limit + " hari terakhir"].map((v, i) => (
                <Button
                  key={v}
                  size="sm"
                  variant="outline"
                  onClick={() =>
                    change({
                      start: day(i === 2 ? 1 - limit : -i),
                      end: day(i === 1 ? -1 : 0),
                    })
                  }
                >
                  {v}
                </Button>
              ))}
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              {(["start", "end"] as const).map((k) => (
                <label className="min-w-0" key={k}>
                  {k === "start" ? "Tanggal mulai" : "Tanggal akhir"}
                  <input
                    type="date"
                    className={input}
                    max={day()}
                    value={filter[k]}
                    onChange={(e) => change({ [k]: e.target.value })}
                  />
                </label>
              ))}
            </div>
            {!(duration >= 1 && duration <= limit) && (
              <p role="alert">Pilih rentang 1–{limit} hari.</p>
            )}
            {filter.end === day() && (
              <p className="text-amber-700">
                Foto hari ini masih dapat bertambah.
              </p>
            )}
            <fieldset className="space-y-3 border-t pt-3">
              <legend className="pr-3 font-medium">Kategori foto</legend>
              <label className="flex gap-2">
                <input
                  type="checkbox"
                  checked={filter.categories.length === categories.length}
                  onChange={(e) =>
                    change({ categories: e.target.checked ? categories : [] })
                  }
                />
                Semua kategori
              </label>
              {categories.map((k) => (
                <label className="flex gap-2" key={k}>
                  <input
                    type="checkbox"
                    checked={filter.categories.includes(k)}
                    onChange={(e) =>
                      change({
                        categories: e.target.checked
                          ? [...filter.categories, k]
                          : filter.categories.filter((x) => x !== k),
                      })
                    }
                  />
                  {labels[k]}
                </label>
              ))}
            </fieldset>
            <Button
              disabled={!valid}
              onClick={() =>
                void run(async () => {
                  setPreview(null);
                  setConsent(false);
                  setPreview(await api.post(base + "/preview", filter));
                })
              }
            >
              <Search />
              Periksa Data
            </Button>
          </fieldset>
          <section className={card} aria-live="polite">
            <h2 className="text-lg font-semibold">Ringkasan backup</h2>
            {!preview ? (
              <p className="text-muted-foreground">
                Periksa data untuk melihat jumlah foto dan estimasi ukuran ZIP.
              </p>
            ) : (
              <>
                {Object.entries(preview.stats).map(([k, v]) => (
                  <div
                    key={k}
                    className="flex justify-between gap-2 border-b pb-2"
                  >
                    <span>{labels[k]}</span>
                    <span className="shrink-0 tabular-nums">
                      {v.count} · {size(v.size)}
                    </span>
                  </div>
                ))}
                {preview.ambiguous && (
                  <p>
                    Foto yang tidak dapat dikaitkan dengan satu klien
                    dikecualikan.
                  </p>
                )}
                {preview.expired > 0 && (
                  <p>{preview.expired} foto sudah kedaluwarsa.</p>
                )}
                {!preview.count ? (
                  <p>Tidak ada foto yang tersedia untuk filter ini.</p>
                ) : (
                  <>
                    <div className="rounded-lg bg-muted p-4">
                      <strong className="text-xl">{preview.count} foto</strong>
                      <p>
                        Estimasi {size(preview.size)} · sekitar{" "}
                        {Math.max(
                          1,
                          Math.ceil(preview.size / preview.part_bytes),
                        )}{" "}
                        ZIP
                      </p>
                    </div>
                    <label className="flex items-start gap-2">
                      <input
                        className="mt-1"
                        type="checkbox"
                        checked={consent}
                        onChange={(e) => setConsent(e.target.checked)}
                      />
                      Saya memastikan pengarsipan internal ini sesuai dengan
                      persetujuan penggunaan data.
                    </label>
                    <Button
                      disabled={!consent || busy}
                      onClick={() => void run(create)}
                    >
                      Buat Backup
                    </Button>
                  </>
                )}
              </>
            )}
            <p className="flex items-start gap-2 text-muted-foreground">
              <ShieldCheck className="size-5 shrink-0" />
              ZIP terenkripsi tersedia maksimal 24 jam. Foto sumber tetap
              tersimpan sesuai kebijakan retensi.
            </p>
          </section>
        </div>
      ) : (
        <div className="space-y-4">
          <p>
            Riwayat 90 hari terakhir. Simpan kata sandi setiap ZIP secara
            terpisah sebelum kedaluwarsa atau menghapus backup.
          </p>
          {jobs.isLoading
            ? "Memuat riwayat…"
            : jobs.data?.length === 0
              ? "Belum ada backup."
              : null}
          {jobs.data?.map((j) => {
            const path = base + "/" + j.id;
            const download = (i: number) =>
              apiDownload(path + "/parts/" + i, {}, j.parts[i].name);
            const act = (verb: string) => () => void run(() => action(j, verb));
            return (
              <fieldset key={j.id} disabled={busy} className={card}>
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <h2 className="text-base font-semibold">
                      {j.summary.client} · {j.summary.site}
                    </h2>
                    <p>
                      {j.selection.start} – {j.selection.end}
                    </p>
                    <p className="text-muted-foreground">
                      Dibuat {stamp(j.created)}
                    </p>
                  </div>
                  <span className="rounded-full bg-muted px-3 py-1 font-medium">
                    {states[j.state]}
                  </span>
                </div>
                {j.state === "processing" && (
                  <div>
                    <progress className="w-full" value={j.progress} max={100} />
                    {j.progress}%
                  </div>
                )}
                <p>
                  {j.summary.count} foto dipilih{" "}
                  {["confirm", "partial", "ready"].includes(j.state) &&
                    " · " + (j.summary.count - j.failures) + " berhasil"}{" "}
                  · {j.summary.expired} kedaluwarsa{" "}
                  {j.failures > 0 && " · " + j.failures + " gagal atau rusak"}
                </p>
                {j.state === "failed" && (
                  <p role="alert">
                    Periksa ketersediaan R2 dan filter. Jika data berubah, pilih
                    Buat ulang.
                  </p>
                )}
                {j.expires && <p>Berlaku hingga {stamp(j.expires)}</p>}
                {j.parts.map((p, i) => (
                  <div
                    key={p.name}
                    className="flex flex-wrap items-center gap-2 border-t pt-3"
                  >
                    <span className="mr-auto break-all">
                      {p.name} · {size(p.size)}
                    </span>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => void run(() => download(i))}
                    >
                      <Download />
                      Unduh
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => void run(() => reveal(j, i))}
                    >
                      Lihat Password
                    </Button>
                  </div>
                ))}
                <div className="flex flex-wrap gap-2">
                  {j.parts.length > 0 && (
                    <>
                      <Button
                        onClick={() =>
                          void run(async () => {
                            for (let i = 0; i < j.parts.length; i++)
                              await download(i);
                          })
                        }
                      >
                        Unduh Semua
                      </Button>
                      <Button
                        variant="outline"
                        onClick={() => void run(() => reveal(j))}
                      >
                        Salin Semua Password
                      </Button>
                      <Button
                        variant="outline"
                        onClick={() =>
                          void run(() =>
                            apiDownload(
                              path + "/checksums",
                              {},
                              "checksums.sha256",
                            ),
                          )
                        }
                      >
                        Unduh checksum
                      </Button>
                      <Button variant="destructive" onClick={act("delete")}>
                        Hapus Backup
                      </Button>
                    </>
                  )}
                  {["queued", "processing", "confirm"].includes(j.state) && (
                    <Button variant="outline" onClick={act("cancel")}>
                      Batalkan
                    </Button>
                  )}
                  {["confirm", "partial", "failed"].includes(j.state) && (
                    <Button onClick={act("retry")}>Coba Lagi</Button>
                  )}
                  {j.state === "confirm" && j.failures < j.summary.count && (
                    <Button variant="outline" onClick={act("partial")}>
                      Lanjutkan Backup Sebagian
                    </Button>
                  )}
                  <Button
                    variant="ghost"
                    onClick={() => {
                      change(j.selection);
                      setHistory(false);
                    }}
                  >
                    Buat ulang
                  </Button>
                </div>
              </fieldset>
            );
          })}
        </div>
      )}
    </div>
  );
}
export default function Page() {
  return (
    <Suspense>
      <BackupPage />
    </Suspense>
  );
}
