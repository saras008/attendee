import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api/client";

type Scope = { office: string; service: string; scope: unknown[]; day: string };
type Score = {
  day: string;
  weights: number[];
  effective: string | null;
  can_manage: boolean;
  measurement: {
    score: number | null;
    values: (number | null)[];
    weights: number[];
  } | null;
  source: string | null;
};
type Output = {
  id: string;
  revision: number;
  task: string;
  unit: string;
  conditions: string;
  target: number;
  reported: number | null;
  accepted: number | null;
  rejected: number | null;
  percent: number | null;
  members: string[];
  can_verify: boolean;
  history: { action: string; amount: number; reason: string; at: string }[];
  issue?: {
    cause: string;
    action: string;
    impact: string;
    reference: string;
    minutes: number;
  };
};
type Jobs = {
  staff: Record<string, string>;
  contracts: Record<string, string>;
  day: string;
  items: Output[];
};
const labels = [
  "Pemenuhan shift",
  "Ketepatan waktu",
  "Pelaksanaan",
  "Kualitas",
  "Penyelesaian masalah",
  "Penilaian klien",
];
const field =
  "block w-full rounded border border-line bg-white p-2 text-sm text-ink";
const path = (office: string) => "admin/dashboard/performance/" + office;

function useSave(prefix: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ url, body }: { url: string; body: unknown }) =>
      api.post(url, body),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: [prefix] });
      if (prefix === "work-outputs")
        await client.invalidateQueries({ queryKey: ["reports"] });
    },
  });
}

function Evaluation({ office, service, scope, day }: Scope) {
  const [weights, setWeights] = useState(false);
  const url = path(office) + "/score";
  const query = useQuery({
    queryKey: ["site-score", scope, office, service, day],
    queryFn: ({ signal }) =>
      api.get<Score>(url, {
        params: { service_line: service, day: day || undefined },
        signal,
      }),
    retry: false,
  });
  const save = useSave("site-score");
  const data = query.data;
  if (query.isError)
    return <p role="alert">Penilaian lokasi tidak tersedia.</p>;
  if (!data) return <p>Memuat penilaian…</p>;
  const result = data.measurement;
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    save.mutate({
      url: url + "?service_line=" + encodeURIComponent(service),
      body: {
        effective: f.get("date"),
        source: f.get("source"),
        kind: weights ? "weights" : "measurement",
        values: labels.map((k) => (f.get(k) === "" ? null : Number(f.get(k)))),
      },
    });
  }
  return (
    <details className="rounded border border-line p-3">
      <summary className="cursor-pointer font-semibold">
        Performa lokasi ·{" "}
        {result?.score == null ? "Data belum cukup" : result.score + "/100"}
      </summary>
      <p className="my-2 text-sm">
        Bobot {data.effective ? "berlaku sejak " + data.effective : "awal"} ·{" "}
        {data.weights.join(" / ")}%
      </p>
      {result && (
        <div className="my-2 text-sm">
          Penilaian {data.day} · {data.source}
          {labels.map((name, i) => (
            <p key={name}>
              {name} ({result.weights[i]}%) ·{" "}
              {result.values[i] ?? "Belum tersedia"}
            </p>
          ))}
        </div>
      )}
      {data.can_manage && (
        <>
          <Button
            size="sm"
            variant="outline"
            onClick={() => {
              setWeights(!weights);
              save.reset();
            }}
          >
            {weights ? "Kembali ke penilaian" : "Atur versi bobot"}
          </Button>
          {(weights || !result) && (
            <form
              key={String(weights) + data.day}
              onSubmit={submit}
              className="mt-3 grid gap-3 sm:grid-cols-3"
            >
              <p className="sm:col-span-3">
                {weights
                  ? "Total bobot wajib 100%."
                  : "Masukkan indikator dari laporan. Kosongkan yang belum tersedia."}
              </p>
              {labels.map((name, i) => (
                <label key={name}>
                  {name}
                  <input
                    className={field}
                    name={name}
                    type="number"
                    min="0"
                    max="100"
                    required={weights}
                    defaultValue={weights ? data.weights[i] : undefined}
                  />
                </label>
              ))}
              <label>
                Tanggal {weights ? "efektif" : "evaluasi"}
                <input
                  className={field}
                  type="date"
                  name="date"
                  defaultValue={data.day}
                  readOnly={!weights}
                  required
                />
              </label>
              <label>
                Rujukan dokumen
                <input
                  className={field}
                  name="source"
                  maxLength={80}
                  required
                />
              </label>
              <Button disabled={save.isPending} className="self-end">
                {weights ? "Simpan versi" : "Simpan penilaian"}
              </Button>
            </form>
          )}
          {save.isError && <p role="alert">{save.error.message}</p>}
          {save.isSuccess && <p role="status">Tersimpan.</p>}
        </>
      )}
    </details>
  );
}

function WorkItem({
  item,
  staff,
  url,
}: {
  item: Output;
  staff: Jobs["staff"];
  url: string;
}) {
  const save = useSave("work-outputs");
  const [issue, setIssue] = useState(false);
  const [verify, setVerify] = useState(false);
  const canVerify =
    item.can_verify && item.reported !== null && item.accepted === null;
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    save.mutate({
      url: url + "/" + item.id,
      body: {
        revision: item.revision,
        action: verify
          ? "verify"
          : item.reported === null
            ? "submit"
            : "correct",
        amount: Number(f.get("amount")),
        reason: f.get("reason"),
        issue:
          issue && !verify
            ? {
                cause: f.get("cause"),
                minutes: Number(f.get("minutes")),
                impact: f.get("impact"),
                action: f.get("action"),
                reference: f.get("reference"),
              }
            : null,
      },
    });
  }
  return (
    <article className="space-y-2 border-t border-line pt-3">
      <h4 className="font-semibold">
        {item.task} · {item.conditions} ·{" "}
        {item.members.map((id) => staff[id]).join(", ")}
      </h4>
      <p>
        Target {item.target} {item.unit} · Dilaporkan {item.reported ?? "—"} ·
        Diterima {item.accepted ?? "—"} · Ditolak {item.rejected ?? "—"}
      </p>
      <strong>
        {item.percent === null
          ? "Belum terverifikasi"
          : item.percent + "% tercapai"}
      </strong>
      {item.issue && (
        <p>
          Kendala {item.issue.cause} · {item.issue.minutes} menit ·{" "}
          {item.issue.impact} · {item.issue.action} · {item.issue.reference}
        </p>
      )}
      <details>
        <summary className="cursor-pointer">Pelaporan dan riwayat</summary>
        {item.history.map((entry) => (
          <p key={entry.at}>
            {new Date(entry.at).toLocaleString("id-ID")} ·{" "}
            {entry.action === "verify"
              ? "Ditolak"
              : entry.action === "correct"
                ? "Koreksi"
                : "Laporan"}{" "}
            {entry.amount} · {entry.reason}
          </p>
        ))}
        {canVerify && (
          <label>
            <input
              type="checkbox"
              checked={verify}
              onChange={(e) => setVerify(e.target.checked)}
            />{" "}
            Verifikasi sebagai pemeriksa
          </label>
        )}
        <form className="mt-2 grid gap-2 sm:grid-cols-3" onSubmit={submit}>
          <label>
            {verify ? "Jumlah ditolak" : "Total hasil dilaporkan"}
            <input
              key={String(verify)}
              className={field}
              type="number"
              min="0"
              max={verify ? (item.reported ?? 0) : 1000000000}
              name="amount"
              required
            />
          </label>
          <label>
            Catatan
            <input className={field} name="reason" maxLength={80} required />
          </label>
          {!verify && (
            <label className="self-center">
              <input
                type="checkbox"
                checked={issue}
                onChange={(e) => setIssue(e.target.checked)}
              />{" "}
              Ada kendala
            </label>
          )}
          {issue &&
            !verify &&
            Object.entries({
              cause: "Penyebab",
              minutes: "Durasi (menit)",
              impact: "Dampak",
              action: "Tindakan",
              reference: "Referensi bukti",
            }).map(([k, label]) => (
              <label key={k}>
                {label}
                <input
                  className={field}
                  name={k}
                  type={k === "minutes" ? "number" : "text"}
                  min="0"
                  max="1440"
                  maxLength={80}
                  required
                />
              </label>
            ))}
          <Button disabled={save.isPending} className="self-end">
            {verify
              ? "Verifikasi hasil"
              : item.reported === null
                ? "Laporkan"
                : "Koreksi dan minta verifikasi ulang"}
          </Button>
        </form>
        {save.isError && <p role="alert">{save.error.message}</p>}
      </details>
    </article>
  );
}

function Work({ office, scope, day }: Scope) {
  const url = path(office) + "/outputs";
  const query = useQuery({
    queryKey: ["work-outputs", scope, office, day],
    queryFn: ({ signal }) =>
      api.get<Jobs>(url, { params: { day: day || undefined }, signal }),
    retry: false,
  });
  const save = useSave("work-outputs");
  const data = query.data;
  if (query.isError)
    return <p role="alert">Data pekerjaan tidak tersedia untuk cakupan ini.</p>;
  if (!data) return <p>Memuat pekerjaan…</p>;
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const f = new FormData(form);
    save.mutate(
      {
        url,
        body: {
          ...Object.fromEntries(f),
          members: f.getAll("members"),
          target: Number(f.get("target")),
        },
      },
      { onSuccess: () => form.reset() },
    );
  }
  return (
    <div className="space-y-3">
      <h3 className="font-semibold">Hasil Manpower · {data.day}</h3>
      <details>
        <summary className="cursor-pointer">
          Tetapkan target individu atau tim
        </summary>
        <form onSubmit={submit} className="mt-3 grid gap-3 sm:grid-cols-3">
          <input type="hidden" name="duty_date" value={data.day} />
          <label>
            Kontrak
            <select name="contract_id" className={field} required>
              {Object.entries(data.contracts).map(([id, n]) => (
                <option key={id} value={id}>
                  {n}
                </option>
              ))}
            </select>
          </label>
          {Object.entries({
            task: "Jenis pekerjaan",
            conditions: "Kondisi kerja",
            unit: "Satuan",
            target: "Target",
          }).map(([k, label]) => (
            <label key={k}>
              {label}
              <input
                className={field}
                type={k === "target" ? "number" : "text"}
                name={k}
                maxLength={k === "unit" ? 24 : 80}
                min="1"
                required
              />
            </label>
          ))}
          <label>
            Petugas (pilih satu atau lebih)
            <select className={field} name="members" multiple required>
              {Object.entries(data.staff).map(([id, n]) => (
                <option value={id} key={id}>
                  {n}
                </option>
              ))}
            </select>
          </label>
          <Button disabled={save.isPending}>Simpan target</Button>
          {save.isError && <p role="alert">{save.error.message}</p>}
        </form>
      </details>
      {!data.items.length && <p>Belum ada target untuk tanggal ini.</p>}
      {data.items.map((item) => (
        <WorkItem
          key={item.id + ":" + item.revision}
          item={item}
          url={url}
          staff={data.staff}
        />
      ))}
    </div>
  );
}

export function PerformancePanel(props: Omit<Scope, "day">) {
  const [day, setDay] = useState("");
  const selection = { ...props, day };
  return (
    <section className="space-y-3 rounded border border-line bg-white p-4 text-sm">
      <label>
        Tanggal kinerja
        <input
          type="date"
          className={field + " max-w-52"}
          value={day}
          onChange={(e) => setDay(e.target.value)}
        />
      </label>
      <Evaluation key={"score" + day} {...selection} />
      {props.service === "manpower" && (
        <Work key={"work" + day} {...selection} />
      )}
    </section>
  );
}
