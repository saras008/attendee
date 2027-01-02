"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { Button } from "@/components/ui/button";
import { useSession } from "@/hooks/use-session";
import { apiRequest } from "@/lib/api/client";
import { field, panel, Posts, type Post, type Save } from "./posts";

type Site = { office_id: string; office_name: string };
type Entry = {
  subject: string;
  version: number;
  at: string;
  details: Record<string, string | boolean>;
};
type Kind = "book" | "incident";
type Guest = {
  id: string;
  name: string;
  host: string;
  badge: string;
  vehicle: string;
  at: string;
};
type Signal = {
  id: string;
  name: string;
  post?: string;
  status: string;
  at: string;
  response_seconds: number | null;
  latitude: number;
  longitude: number;
  push: string;
  escalated: boolean;
};
const views = {
  posts: "Pos",
  book: "Buku mutasi",
  incident: "Insiden",
  visitors: "Tamu aktif",
  gap: "Keterlambatan serah terima",
};
const categories = {
  book: {
    shift: "Ganti tugas",
    handover: "Serah terima",
    finding: "Temuan",
    inventory: "Inventaris",
  },
  incident: {
    loss: "Kehilangan",
    damage: "Kerusakan",
    intrusion: "Akses tidak sah",
    disturbance: "Gangguan",
    accident: "Kecelakaan",
    fire: "Kebakaran",
    medical: "Medis",
    disaster: "Bencana",
    suspicious: "Temuan mencurigakan",
    other: "Lainnya",
  },
};
const stamp = (s: string) =>
  new Date(s).toLocaleString("id-ID", { timeZoneName: "short" });
const pending = "Data tidak tersedia. Periksa akses atau perbarui halaman.";

export default function SecurityPage() {
  return (
    <Suspense fallback={<p>Memuat lokasi…</p>}>
      <LocationPicker />
    </Suspense>
  );
}

function LocationPicker() {
  const params = useSearchParams();
  const { session } = useSession();
  const [selection, setSelection] = useState(params.get("office_id") ?? "");
  const actor = session?.permissions;
  const scope = JSON.stringify([
    actor?.user_id,
    actor?.roles,
    actor?.office_ids,
    actor?.organization_ids,
  ]);
  const sites = useQuery({
    queryKey: ["security-sites", scope],
    enabled: !!actor,
    retry: false,
    queryFn: ({ signal }) =>
      apiRequest<Site[]>("admin/dashboard/services", {
        params: { service_line: "security" },
        signal,
      }),
  });
  const id = sites.data?.find((s) => s.office_id === selection)?.office_id;
  return (
    <div className="space-y-4 text-sm">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="font-display text-3xl font-bold">
          Operasional Security
        </h1>
        <Link
          href="/patrol/monitoring"
          className="font-semibold text-primary underline"
        >
          Monitoring patroli
        </Link>
      </header>
      {sites.isError ? (
        <p role="alert">{pending}</p>
      ) : sites.isPending ? (
        <p>Memuat lokasi…</p>
      ) : (
        <>
          <label>
            Lokasi{" "}
            <select
              className={field}
              value={id ?? ""}
              onChange={(e) => setSelection(e.target.value)}
            >
              <option value="">Pilih lokasi</option>
              {sites.data.map((s) => (
                <option key={s.office_id} value={s.office_id}>
                  {s.office_name}
                </option>
              ))}
            </select>
          </label>
          {id && <Workspace key={scope + id} site={id} scope={scope} />}
        </>
      )}
    </div>
  );
}

function Workspace({ site, scope }: { site: string; scope: string }) {
  const client = useQueryClient();
  const [tab, setTab] = useState<keyof typeof views>("posts");
  const [edit, setEdit] = useState<Entry>();
  const [generation, setGeneration] = useState(0);
  const [history, setHistory] = useState("");
  const base = "guard/security/" + site + "/";
  const root = ["security-ops", scope, site];
  const request = useMutation({
    mutationFn: ({
      path,
      body,
      method,
    }: {
      path: string;
      body?: unknown;
      method: string;
    }) =>
      apiRequest(path.startsWith("guard/sos/") ? path : base + path, {
        method,
        json: body,
      }),
    onSuccess: async (_, input) => {
      if (["visitors", "incident", "book"].includes(input.path)) {
        setGeneration((v) => v + 1);
        setEdit(undefined);
      }
      await client.invalidateQueries({ queryKey: root });
    },
  });
  const save: Save = (path, body, method = "POST") =>
    request.mutate({ path, body, method });
  const posts = useQuery({
    queryKey: [...root, "posts"],
    queryFn: ({ signal }) => apiRequest<Post[]>(base + "posts", { signal }),
    retry: false,
    refetchInterval: 30000,
  });
  const events = useQuery({
    queryKey: [...root, "emergency"],
    queryFn: ({ signal }) =>
      apiRequest<Signal[]>(base + "emergency", { signal }),
    retry: false,
    refetchInterval: 3000,
  });
  const records = useQuery({
    queryKey: [...root, "history", tab, history],
    enabled: ["book", "incident", "gap"].includes(tab),
    queryFn: ({ signal }) =>
      apiRequest<Entry[]>(base + "history/" + tab, {
        signal,
        params: { subject: history || undefined },
      }),
    retry: false,
    refetchInterval: 30000,
  });
  const guests = useQuery({
    queryKey: [...root, "visitors"],
    enabled: tab === "visitors",
    queryFn: ({ signal }) => apiRequest<Guest[]>(base + "visitors", { signal }),
    retry: false,
    refetchInterval: 30000,
  });
  return (
    <fieldset disabled={request.isPending} className="min-w-0 space-y-4">
      {events.isError ? (
        <p role="alert" className="text-red-800">
          SOS tidak tersedia. Periksa pusat komando.
        </p>
      ) : (
        events.data?.map((e) => <Emergency key={e.id} item={e} save={save} />)
      )}
      <nav aria-label="Kegiatan Security" className="flex flex-wrap gap-2">
        {Object.entries(views).map(([k, v]) => (
          <Button
            key={k}
            variant={k === tab ? "default" : "outline"}
            aria-pressed={k === tab}
            onClick={() => {
              setTab(k as keyof typeof views);
              setEdit(undefined);
              setHistory("");
              request.reset();
            }}
          >
            {v}
          </Button>
        ))}
      </nav>
      {request.isError && (
        <p role="alert" className="text-red-800">
          {request.error.message}
        </p>
      )}
      {request.isSuccess && <p role="status">Perubahan tercatat.</p>}
      {tab === "visitors" ? (
        guests.isError ? (
          <p role="alert">{pending}</p>
        ) : (
          guests.data && (
            <Guests key={generation} rows={guests.data} save={save} />
          )
        )
      ) : posts.isError ? (
        <p role="alert">{pending}</p>
      ) : posts.isPending ? (
        <p>Memuat pos…</p>
      ) : tab === "posts" ? (
        <Posts posts={posts.data} save={save} />
      ) : (
        <div className="space-y-3">
          {tab !== "gap" && !history && (
            <EntryForm
              key={tab + generation + (edit?.subject ?? "")}
              kind={tab}
              edit={edit}
              posts={posts.data}
              save={save}
              cancel={() => setEdit(undefined)}
            />
          )}
          {history && (
            <Button variant="outline" onClick={() => setHistory("")}>
              Kembali ke catatan terkini
            </Button>
          )}
          {records.isError ? (
            <p role="alert">{pending}</p>
          ) : records.isPending ? (
            <p>Memuat catatan…</p>
          ) : records.data.length === 0 ? (
            <p>Belum ada catatan.</p>
          ) : (
            records.data.map((row) => (
              <article className={panel} key={row.subject + row.version}>
                <h2 className="font-semibold">
                  {row.details.post_name} · {stamp(row.at)} · versi{" "}
                  {row.version}
                </h2>
                {row.details.number && (
                  <p>
                    {row.details.number} ·{" "}
                    {row.details.approved
                      ? "Disetujui"
                      : "Menunggu persetujuan"}
                  </p>
                )}
                {row.details.end && (
                  <p>
                    Serah terima belum selesai saat pergantian{" "}
                    {stamp(String(row.details.end))}. Peringatan telah dibuat.
                  </p>
                )}
                {tab !== "gap" && (
                  <p>
                    {
                      Object.entries(categories[tab]).find(
                        ([k]) => k === row.details.category,
                      )?.[1]
                    }{" "}
                    · {row.details.author}
                  </p>
                )}
                <p>{row.details.detail}</p>
                {Object.entries({
                  inventory: "Inventaris",
                  keys: "Kunci dan akses",
                  evidence: "Bukti",
                  action: "Tindakan",
                  outcome: "Hasil",
                  investigation: "Investigasi internal",
                  reviewer: "Peninjau",
                  priority: "Prioritas",
                }).map(([k, label]) =>
                  row.details[k] ? (
                    <p key={k}>
                      {label} · {row.details[k]}
                    </p>
                  ) : null,
                )}
                {row.details.unresolved && <strong>Perlu tindak lanjut</strong>}
                {tab !== "gap" && !history && (
                  <div className="flex flex-wrap gap-2">
                    <Button
                      variant="outline"
                      onClick={() => {
                        setEdit(row);
                        window.scrollTo({ top: 0 });
                      }}
                    >
                      Koreksi
                    </Button>
                    <Button
                      variant="outline"
                      onClick={() => {
                        setHistory(row.subject);
                        setEdit(undefined);
                      }}
                    >
                      Riwayat
                    </Button>
                    {tab === "incident" && !row.details.approved && (
                      <Button
                        onClick={() =>
                          save(
                            "approve/" +
                              row.subject +
                              "?version=" +
                              row.version,
                          )
                        }
                      >
                        Setujui laporan
                      </Button>
                    )}
                  </div>
                )}
              </article>
            ))
          )}
        </div>
      )}
    </fieldset>
  );
}

function EntryForm({
  kind,
  edit,
  posts,
  save,
  cancel,
}: {
  kind: Kind;
  edit?: Entry;
  posts: Post[];
  save: Save;
  cancel: () => void;
}) {
  const incident = kind === "incident";
  const [key] = useState(() => crypto.randomUUID());
  return (
    <details className={panel} open={!!edit}>
      <summary className="cursor-pointer font-semibold">
        {edit ? "Koreksi catatan" : "Tambah catatan"}
      </summary>
      <form
        className="grid gap-3 sm:grid-cols-2"
        onSubmit={(e) => {
          e.preventDefault();
          const f = new FormData(e.currentTarget);
          save(kind, {
            ...Object.fromEntries(f),
            subject: edit?.subject ?? key,
            version: edit?.version ?? 0,
            ...(!incident && { unresolved: f.has("unresolved") }),
          });
        }}
      >
        <select
          className={field}
          name="post_id"
          aria-label="Pos"
          defaultValue={String(edit?.details.post_id ?? "")}
          required
        >
          <option value="">Pilih pos</option>
          {posts.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>
        <select
          name="category"
          aria-label="Kategori"
          className={field}
          defaultValue={String(edit?.details.category ?? "")}
        >
          {Object.entries(categories[kind]).map(([k, label]) => (
            <option key={k} value={k}>
              {label}
            </option>
          ))}
        </select>
        {incident ? (
          <select
            name="priority"
            aria-label="Prioritas"
            className={field}
            defaultValue={String(edit?.details.priority ?? "normal")}
          >
            <option value="normal">Biasa</option>
            <option value="high">Tinggi</option>
            <option value="critical">Kritis</option>
          </select>
        ) : (
          <label>
            <input
              name="unresolved"
              type="checkbox"
              defaultChecked={!!edit?.details.unresolved}
            />{" "}
            Perlu tindak lanjut
          </label>
        )}
        {Object.entries({
          detail: "Kronologi",
          evidence: "Referensi bukti",
          ...(incident
            ? {
                action: "Tindakan",
                outcome: "Hasil",
                investigation: "Investigasi internal",
              }
            : { inventory: "Inventaris", keys: "Kunci dan akses" }),
        }).map(([k, v]) => (
          <label key={k}>
            {v}
            <textarea
              name={k}
              className={field + " block w-full"}
              required={k === "detail" || (incident && k !== "investigation")}
              defaultValue={String(edit?.details[k] ?? "")}
            />
          </label>
        ))}
        <Button type="submit">Simpan versi</Button>
        {edit && (
          <Button type="button" variant="outline" onClick={cancel}>
            Batal
          </Button>
        )}
      </form>
    </details>
  );
}

function Guests({ rows, save }: { rows: Guest[]; save: Save }) {
  const [key] = useState(() => crypto.randomUUID());
  return (
    <section className={panel}>
      <h2 className="font-semibold">
        Daftar darurat · {rows.length} tamu aktif
      </h2>
      <form
        className="grid gap-2 sm:grid-cols-3"
        onSubmit={(e) => {
          e.preventDefault();
          const f = new FormData(e.currentTarget);
          save("visitors", {
            ...Object.fromEntries(f),
            badge: f.get("badge") || null,
            vehicle: f.get("vehicle") || null,
            request_id: key,
          });
        }}
      >
        {Object.entries({
          visitor_name: "Nama tamu",
          host_name: "Penerima",
          purpose: "Tujuan",
          badge: "Kartu",
          vehicle: "Kendaraan",
        }).map(([k, v]) => (
          <input
            key={k}
            name={k}
            className={field}
            placeholder={v}
            aria-label={v}
            required={k !== "badge" && k !== "vehicle"}
          />
        ))}
        <select
          className={field}
          name="admission"
          aria-label="Izin masuk"
          required
          defaultValue=""
        >
          <option value="">Izin masuk</option>
          <option value="host">Penerima menyetujui</option>
          <option value="supervisor">Pengawas menyetujui</option>
        </select>
        <Button type="submit">Catat kunjungan</Button>
      </form>
      {rows.map((r) => (
        <p key={r.id}>
          {r.name} · {r.host} · {r.badge} · {r.vehicle} · {stamp(r.at)}{" "}
          <Button variant="outline" onClick={() => save("exit/" + r.id)}>
            Catat keluar
          </Button>
        </p>
      ))}
    </section>
  );
}

function Emergency({ item: e, save }: { item: Signal; save: Save }) {
  const [reason, setReason] = useState("");
  return (
    <article role="alert" className={panel + " border-red-400 text-red-900"}>
      <strong>
        SOS · {e.name} · {e.post ?? "Pos belum diketahui"} · {stamp(e.at)}
      </strong>
      <p>
        Lokasi terakhir {e.latitude}, {e.longitude} · {e.status} · Push {e.push}{" "}
        · {e.escalated ? "Dieskalasi" : "Belum dieskalasi"}
      </p>
      {e.response_seconds != null && (
        <p>Respons awal {Math.round(e.response_seconds)} detik</p>
      )}
      <div className="flex flex-wrap gap-2">
        <input
          className={field}
          aria-label="Alasan"
          placeholder="Alasan tindakan"
          value={reason}
          onChange={(ev) => setReason(ev.target.value)}
        />
        {e.status === "open" && (
          <Button
            onClick={() =>
              save("guard/sos/" + e.id + "/action", { action: "acknowledge" })
            }
          >
            Terima SOS
          </Button>
        )}
        {!e.escalated && (
          <Button
            disabled={reason.trim().length < 3}
            onClick={() => save("escalate/" + e.id, { reason })}
          >
            Eskalasi
          </Button>
        )}
        <Button
          disabled={reason.trim().length < 3}
          onClick={() =>
            save("guard/sos/" + e.id + "/action", { action: "resolve", reason })
          }
        >
          Selesaikan SOS
        </Button>
      </div>
    </article>
  );
}
