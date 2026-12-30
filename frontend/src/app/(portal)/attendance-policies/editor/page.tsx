"use client";

import { useSession } from "@/hooks/use-session";
import Link from "next/link";
import { Suspense, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, ArrowRight, Check, Save } from "lucide-react";
import { PageHeader } from "@/components/shared/page-header";
import { Alert, LoadingBlock } from "@/components/ui/feedback";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/select";
import { useToast } from "@/components/ui/toast";
import { api } from "@/lib/api/client";
import {
  display,
  fields,
  location,
  root,
  scope,
  source,
  useCatalog,
  verification,
  type Catalog,
  type Draft,
  type Impact,
  type Rules,
  type Version,
} from "../policy";
import { Decision } from "../workflow";
import { Review } from "../review";

const home = "/attendance-policies";
const steps = [
  "Informasi dasar",
  "Lokasi & GPS",
  "Verifikasi identitas",
  "Waktu & shift",
  "Luring & persetujuan",
  "Tinjau kebijakan",
];

export default function EditorPage() {
  return (
    <Suspense fallback={<LoadingBlock label="Memuat formulir…" />}>
      <LoadEditor />
    </Suspense>
  );
}

function LoadEditor() {
  const params = useSearchParams();
  const catalog = useCatalog();
  if (catalog.isError) return <Alert variant="destructive">{catalog.error.message}</Alert>;
  if (!catalog.data) return <LoadingBlock label="Memuat formulir…" />;
  if (!catalog.data.manage) return <Alert variant="destructive">Akses pengelolaan diperlukan.</Alert>;
  const id = params.get("from") || params.get("copy");
  const original = catalog.data.items.find((v) => v.id === id);
  if (id && !original)
    return (
      <Alert variant="destructive">
        Versi tidak ditemukan. <Link href={home}>Kembali ke daftar</Link>
      </Alert>
    );
  return <Editor key={params.toString()} data={catalog.data} original={original} copy={params.has("copy")} />;
}

function Editor({ data, original, copy }: { data: Catalog; original?: Version; copy: boolean }) {
  const locked = Boolean(original && !copy);
  const [step, setStep] = useState(0);
  const [visited, setVisited] = useState([0]);
  const [level, setLevel] = useState(original ? scope(original) : "organization");
  const [form, setForm] = useState<Draft>(() => ({
    name: copy ? (original?.name ?? "") + " (salinan)" : (original?.name ?? ""),
    code: locked ? original!.code : "",
    description: original?.description ?? "",
    reason: locked && original?.state === "draft" ? original.reason : "",
    office_id: original?.office_id ?? null,
    position_id: original?.position_id ?? null,
    effective_from: locked && original?.state === "draft" ? original.effective_from : data.today,
    effective_until: locked && original?.state === "draft" ? original.effective_until : null,
    rules: { ...(!original?.office_id ? data.defaults : {}), ...original?.rules },
  }));
  const router = useRouter();
  const client = useQueryClient();
  const { toast } = useToast();
  const [saved, setSaved] = useState<Version>();
  const save = useMutation({
    mutationFn: (_reviewNow: boolean) => api.post<Version>(root + "/drafts", form),
    onSuccess: async (v, reviewNow) => {
      await client.invalidateQueries({ queryKey: ["attendance-policies"] });
      toast({ title: "Draf " + v.code + " v" + v.version + " tersimpan", variant: "success" });
      if (reviewNow) setSaved(v);
      else router.push(home);
    },
  });
  function change(diff: Partial<Draft>) {
    save.reset();
    setForm({ ...form, ...diff });
  }
  const invalid = !/^[A-Z0-9_-]{1,50}$/.test(form.code)
    ? "Gunakan huruf, angka, tanda hubung, atau garis bawah untuk kode."
    : !locked && data.items.some((v) => v.code === form.code)
      ? "Kode sudah dipakai. Gunakan menu Buat versi baru."
      : !form.name.trim() || !form.reason.trim()
        ? "Lengkapi nama dan alasan perubahan."
        : level !== "organization" && !form.office_id
          ? "Pilih lokasi kerja."
          : level === "position" && !form.position_id
            ? "Pilih jabatan."
            : !form.effective_from || (form.effective_until && form.effective_until < form.effective_from)
              ? "Periksa masa berlaku."
              : "";
  const invalidRule = Object.entries(form.rules).find(([k, v]) => {
    const field = fields[k];
    return (
      field?.[2] != null &&
      (typeof v !== "number" || !Number.isInteger(v) || v < field[2] || v > (field[3] ?? Infinity))
    );
  });
  const { session } = useSession();
  const probe = step === 5 ? form : { ...form, rules: {} };
  const impact = useQuery({
    queryKey: [
      "attendance-policies",
      "impact",
      session?.permissions.organization_id,
      session?.permissions.user_id,
      probe,
    ],
    queryFn: () => api.post<Impact>(root + "/impact", probe),
    enabled: !invalid && !invalidRule && step > 0,
    retry: false,
  });
  const review = impact.data;
  function go(i: number) {
    setStep(i);
    setVisited((old) => (old.includes(i) ? old : [...old, i]));
  }
  function rule(key: string, value?: Rules[string]) {
    const rules = { ...form.rules };
    if (value === undefined) delete rules[key];
    else rules[key] = value;
    change({ rules });
  }
  if (saved)
    return (
      <div className="space-y-5">
        <Link href={home} className="text-sm text-blue-700">
          Kembali ke daftar
        </Link>
        <PageHeader title={saved.name + " · v" + saved.version} description={saved.reason} />
        <Decision
          row={{ ...saved, state: "draft", historical: false }}
          viewer={data.viewer_id}
          close={() => router.push(home)}
        />
      </div>
    );
  const disabled = Boolean(invalid || invalidRule || save.isPending);
  const action = (
    <Button disabled={disabled} onClick={() => save.mutate(false)}>
      <Save />
      {save.isPending ? "Menyimpan…" : "Simpan Draf"}
    </Button>
  );
  const title = copy
    ? "Duplikat kebijakan"
    : !original
      ? "Buat Kebijakan"
      : original.state === "draft"
        ? "Ubah draf"
        : "Buat versi baru";
  return (
    <div className="space-y-5">
      <Link href={home} className="inline-flex items-center gap-2 text-sm text-blue-700">
        <ArrowLeft size={15} />
        Kebijakan Absensi
      </Link>
      <PageHeader
        title={title}
        description={
          locked
            ? "Disimpan sebagai versi berikutnya dari " + form.code + ". Aturan aktif tetap berlaku."
            : "Simpan draf untuk melanjutkan pengaturan nanti."
        }
        actions={action}
      />
      {save.error && <Alert variant="destructive">{save.error.message}</Alert>}
      <div className="grid grid-cols-1 items-start gap-5 lg:grid-cols-[15rem_minmax(0,1fr)]">
        <nav aria-label="Tahap pembuatan" className="min-w-0 rounded-xl border bg-card p-3">
          <div className="px-2 pb-3 pt-1 text-sm font-medium">
            Tahap {step + 1} dari 6
            <progress
              className="mt-2 block h-1.5 w-full accent-blue-600"
              value={visited.length}
              max={6}
              aria-label="Tahap dikunjungi"
            />
          </div>
          <Select
            className="lg:hidden"
            aria-label="Pilih tahap"
            value={step}
            onChange={(e) => go(Number(e.target.value))}
          >
            {steps.map((label, i) => (
              <option key={label} value={i} disabled={Boolean(i && invalid)}>
                {i + 1}. {label}
              </option>
            ))}
          </Select>
          <div className="hidden gap-1 lg:flex lg:flex-col">
            {steps.map((label, i) => (
              <button
                key={label}
                disabled={Boolean(i && invalid)}
                aria-current={step === i ? "step" : undefined}
                className={
                  "flex items-center gap-2 whitespace-nowrap rounded-lg p-2.5 text-left text-sm disabled:opacity-50 " +
                  (step === i ? "bg-blue-50 font-semibold text-blue-800" : "hover:bg-slate-50")
                }
                onClick={() => go(i)}
              >
                <span
                  className={
                    "flex size-6 items-center justify-center rounded-full text-xs " +
                    (step === i ? "bg-primary text-white" : "border")
                  }
                >
                  {visited.includes(i) && step !== i ? <Check size={14} /> : i + 1}
                </span>
                {label}
              </button>
            ))}
          </div>
        </nav>
        <section className="min-w-0 space-y-5 rounded-xl border bg-card p-4 sm:p-6">
          <div>
            <h2 className="text-lg font-semibold">{steps[step]}</h2>
            {step > 0 && (
              <p className="mt-1 text-sm text-slate-500">
                {form.name} · {location(form, data)}
              </p>
            )}
          </div>
          {step === 0 ? (
            <div className="grid grid-cols-1 gap-4 text-sm sm:grid-cols-2 [&_label]:grid [&_label]:gap-1.5">
              <label>
                Kode
                <Input
                  disabled={locked}
                  maxLength={50}
                  value={form.code}
                  onChange={(e) => change({ code: e.target.value.toUpperCase() })}
                  placeholder="Contoh SEC-PUSAT"
                />
              </label>
              <label>
                Nama
                <Input maxLength={150} value={form.name} onChange={(e) => change({ name: e.target.value })} />
              </label>
              <label className="sm:col-span-2">
                Deskripsi (opsional)
                <Input
                  maxLength={1000}
                  value={form.description ?? ""}
                  onChange={(e) => change({ description: e.target.value })}
                />
              </label>
              <label>
                Cakupan
                <Select
                  disabled={locked}
                  value={level}
                  onChange={(e) => {
                    const next = e.target.value;
                    setLevel(next);
                    change({
                      office_id: next === "organization" ? null : form.office_id,
                      position_id: null,
                      effective_until: null,
                      rules:
                        next === "organization"
                          ? { ...data.defaults, ...form.rules }
                          : level === "organization"
                            ? {}
                            : form.rules,
                    });
                  }}
                >
                  <option value="organization">Seluruh organisasi</option>
                  <option value="office">Lokasi kerja</option>
                  <option value="position">Lokasi dan jabatan</option>
                </Select>
              </label>
              {level !== "organization" && (
                <label>
                  Lokasi kerja
                  <Select
                    disabled={locked}
                    value={form.office_id ?? ""}
                    onChange={(e) => change({ office_id: e.target.value || null })}
                  >
                    <option value="">Pilih lokasi</option>
                    {data.offices.map((o) => (
                      <option key={o.id} value={o.id}>
                        {o.name}
                      </option>
                    ))}
                  </Select>
                </label>
              )}
              {level === "position" && (
                <label>
                  Jabatan
                  <Select
                    disabled={locked}
                    value={form.position_id ?? ""}
                    onChange={(e) => change({ position_id: e.target.value || null })}
                  >
                    <option value="">Pilih jabatan</option>
                    {data.positions.map((o) => (
                      <option key={o.id} value={o.id}>
                        {o.name}
                      </option>
                    ))}
                  </Select>
                </label>
              )}
              <label>
                Mulai berlaku
                <Input
                  type="date"
                  value={form.effective_from}
                  onChange={(e) => change({ effective_from: e.target.value })}
                />
              </label>
              {level !== "organization" ? (
                <label>
                  Hari terakhir (opsional)
                  <Input
                    type="date"
                    min={form.effective_from}
                    value={form.effective_until ?? ""}
                    onChange={(e) => change({ effective_until: e.target.value || null })}
                  />
                </label>
              ) : (
                <p className="self-end text-slate-500">
                  Kebijakan dasar berlaku sampai penggantinya disahkan.
                </p>
              )}
              <label className="sm:col-span-2">
                Alasan perubahan
                <textarea
                  className="rounded-md border p-3"
                  maxLength={500}
                  rows={3}
                  value={form.reason}
                  onChange={(e) => change({ reason: e.target.value })}
                />
              </label>
              {invalid && <p className="text-slate-600 sm:col-span-2">{invalid}</p>}
            </div>
          ) : step < 5 ? (
            <>
              {step === 2 && (
                <p className="text-sm">
                  Verifikasi efektif ·{" "}
                  <strong>{verification({ ...review?.parent.rules, ...form.rules })}</strong>. Jika pencocokan
                  wajah dimatikan, swafoto tetap wajib.
                </p>
              )}
              <div className="divide-y">
                {Object.entries(fields)
                  .filter(([, f]) => f[1] === step)
                  .map(([key, [label, , min, max, unit]]) => {
                    const inherited = !(key in form.rules);
                    const value = form.rules[key] ?? review?.parent.rules[key];
                    return (
                      <div
                        key={key}
                        className="grid items-center gap-3 py-4 text-sm md:grid-cols-[minmax(0,1fr)_10rem_9rem]"
                      >
                        <div>
                          <p className="font-medium">{label}</p>
                          <p className="mt-1 text-xs text-slate-500">
                            {inherited
                              ? review
                                ? source(review.parent, key)
                                : "Memeriksa induk…"
                              : "Diatur di sini"}
                          </p>
                        </div>
                        {form.office_id ? (
                          <Select
                            aria-label={"Sumber " + label}
                            value={inherited ? "parent" : "custom"}
                            onChange={(e) =>
                              rule(
                                key,
                                e.target.value === "parent" ? undefined : (value ?? data.defaults[key]),
                              )
                            }
                          >
                            <option value="parent">Ikuti induk</option>
                            <option value="custom">Atur khusus</option>
                          </Select>
                        ) : (
                          <span className="hidden md:block" />
                        )}
                        {inherited ? (
                          <strong>{display(key, value)}</strong>
                        ) : min != null ? (
                          <div className="flex items-center gap-2">
                            <Input
                              aria-label={label}
                              type="number"
                              value={String(value)}
                              min={min}
                              max={max}
                              onChange={(e) => rule(key, e.target.value === "" ? "" : Number(e.target.value))}
                            />
                            <span>{unit}</span>
                          </div>
                        ) : key === "outside_geofence_action" ? (
                          <Select
                            aria-label={label}
                            value={String(value)}
                            onChange={(e) => rule(key, e.target.value)}
                          >
                            <option value="reject">Tolak</option>
                            <option value="review">Tinjau</option>
                          </Select>
                        ) : (
                          <Select
                            aria-label={label}
                            value={String(value)}
                            onChange={(e) => rule(key, e.target.value === "true")}
                          >
                            <option value="true">Ya</option>
                            <option value="false">Tidak</option>
                          </Select>
                        )}
                      </div>
                    );
                  })}
              </div>
            </>
          ) : review ? (
            <>
              {" "}
              <Review review={review} />
              <p className="text-sm">
                Simpan draf, lalu pilih Tinjau penerbitan pada menu aksi draf untuk melanjutkan.
              </p>
            </>
          ) : (
            !invalidRule && impact.isPending && <LoadingBlock label="Menghitung dampak…" />
          )}
          {impact.isError && step > 0 && <Alert variant="destructive">{impact.error.message}</Alert>}
          {invalidRule && (
            <Alert variant="warning">
              Periksa nilai {fields[invalidRule[0]][0]} pada tahap {fields[invalidRule[0]][1] + 1}.
            </Alert>
          )}
          <div className="flex justify-between gap-3 border-t pt-4">
            <Button variant="outline" disabled={step === 0} onClick={() => go(step - 1)}>
              Kembali
            </Button>
            {step < 5 ? (
              <Button disabled={disabled} onClick={() => go(step + 1)}>
                Lanjut
                <ArrowRight />
              </Button>
            ) : (
              <Button disabled={disabled || !review} onClick={() => save.mutate(true)}>
                Simpan dan tinjau penerbitan
              </Button>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
