"use client";

import { useState } from "react";
import { Renewal } from "./renewal";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
} from "@/components/ui/dialog";

const labels = {
  parent: "Nomor perjanjian induk",
  title: "Nama kontrak",
  minimum: "Kebutuhan minimum",
  competencies: "Kompetensi",
  hours: "Jam layanan",
  pattern: "Pola sif",
  sla: "SLA",
  standard: "Standar",
  provider_pic: "PIC internal",
  client_pic: "PIC klien",
  document: "Referensi dokumen",
  sharing: "Ketentuan berbagi informasi",
  reason: "Alasan",
};
const operations = {
  amend: "Ketentuan dan amandemen",
  suspend: "Tangguhkan",
  resume: "Aktifkan kembali",
  terminate: "Hentikan lebih awal",
  cancel: "Batalkan sebelum berlaku",
  archive: "Arsipkan",
};
const statuses: Record<string, string> = {
  draft: "Draf",
  pending: "Menunggu persetujuan",
  approved: "Disetujui",
  rejected: "Ditolak",
  withdrawn: "Ditarik",
  active: "Aktif",
  inactive: "Nonaktif",
  scheduled: "Terjadwal",
  ended: "Berakhir",
  suspend: "Ditangguhkan",
  terminate: "Dihentikan",
  cancel: "Dibatalkan",
  archive: "Diarsipkan",
};
type Version = {
  id: string;
  version: number;
  operation: keyof typeof operations;
  effective: string;
  status: string;
  own: boolean;
  can_review: boolean;
  decision_note?: string;
  details: Record<string, string | number | null>;
};
type Contract = {
  id: string;
  reference: string | null;
  client: string;
  service: string;
  start: string;
  end: string | null;
  today: string;
  day: string;
  state: string;
  commercial: boolean;
  effective_version: number | null;
  versions: Version[];
};
const path = "contract-terms/";

function ContractPanel({ contract: c }: { contract: Contract }) {
  const cache = useQueryClient();
  const [operation, setOperation] = useState("amend");
  const latest = c.versions[0];
  const pending = latest && ["draft", "pending"].includes(latest.status);
  const current = c.versions.find((v) => v.version === c.effective_version);
  const baseline = c.versions.find(
    (v) => v.status === "approved" && v.operation === "amend",
  );
  const mutation = useMutation({
    mutationFn: ({
      id,
      body,
    }: {
      id?: string;
      body: Record<string, unknown>;
    }) => api.post(path + c.id + (id ? "/" + id : ""), body),
    onSuccess: async () => {
      await Promise.all(
        ["contract-terms", "site-clients", "service-complaints"].map((key) =>
          cache.invalidateQueries({ queryKey: [key] }),
        ),
      );
    },
  });
  return (
    <section className="space-y-3 rounded-lg border p-4 text-sm">
      <h3 className="font-semibold">
        {c.client} · {c.service} · {c.reference || c.id.slice(0, 8)}
      </h3>
      <p>
        {c.start} – {c.end || "tanpa akhir"} · {statuses[c.state]}
      </p>
      <p>
        {current
          ? "Versi " +
            current.version +
            " · " +
            current.details.minimum +
            " personel minimum · Induk " +
            current.details.parent
          : "Belum ada ketentuan disetujui pada tanggal ini."}
      </p>
      {c.end && <Renewal id={c.id} driver={c.service === "driver"} />}
      {c.versions.map((v) => (
        <details key={v.id} className="border-t pt-2">
          <summary className="cursor-pointer">
            Versi {v.version} · {operations[v.operation]} · {v.effective} ·{" "}
            {statuses[v.status]}
          </summary>
          <dl className="my-2 grid grid-cols-2 gap-1">
            {Object.entries({
              ...labels,
              amount_idr: "Nilai (Rp)",
              billing_method: "Metode penagihan",
            }).map(([field, label]) =>
              v.details[field] != null ? (
                <div key={field} className="break-words">
                  <dt className="text-slate-500">{label}</dt>
                  <dd>{v.details[field]}</dd>
                </div>
              ) : null,
            )}
          </dl>
          {v.decision_note && <p>Catatan keputusan · {v.decision_note}</p>}
          {v === latest && pending && (v.own || v.can_review) && (
            <form
              className="grid gap-2"
              onSubmit={(e) => {
                e.preventDefault();
                const action = (
                  e.nativeEvent as SubmitEvent
                ).submitter?.getAttribute("value");
                if (action)
                  mutation.mutate({
                    id: v.id,
                    body: {
                      action,
                      note: new FormData(e.currentTarget).get("note"),
                    },
                  });
              }}
            >
              <label>
                Catatan keputusan
                <Input name="note" required maxLength={150} />
              </label>
              <div className="flex gap-2">
                {v.own && v.status === "draft" && (
                  <Button disabled={mutation.isPending} value="submit">
                    Ajukan
                  </Button>
                )}
                {v.own && (
                  <Button
                    disabled={mutation.isPending}
                    variant="outline"
                    value="withdraw"
                  >
                    Tarik pengajuan
                  </Button>
                )}
                {v.can_review && (
                  <>
                    <Button disabled={mutation.isPending} value="approve">
                      Setujui
                    </Button>
                    <Button
                      disabled={mutation.isPending}
                      variant="outline"
                      value="reject"
                    >
                      Tolak
                    </Button>
                  </>
                )}
              </div>
            </form>
          )}
        </details>
      ))}
      {!pending && c.state !== "archive" && (
        <details>
          <summary className="cursor-pointer font-medium text-blue-700">
            Ajukan versi baru
          </summary>
          <form
            className="mt-3 grid gap-3 sm:grid-cols-2"
            onSubmit={(e) => {
              e.preventDefault();
              const form = new FormData(e.currentTarget);
              const body: Record<string, unknown> = {
                ...Object.fromEntries(form),
                version: latest?.version ?? 0,
                minimum: Number(form.get("minimum")),
                draft: form.has("draft"),
              };
              if (form.get("amount_idr") || form.get("billing_method"))
                body.amount_idr =
                  form.get("amount_idr") !== ""
                    ? Number(form.get("amount_idr"))
                    : null;
              else {
                delete body.amount_idr;
                delete body.billing_method;
              }
              mutation.mutate({ body });
            }}
          >
            <label>
              Tindakan
              <select
                className="ops-field"
                name="operation"
                value={operation}
                onChange={(e) => setOperation(e.target.value)}
              >
                {Object.entries(operations).map(([key, value]) => (
                  <option key={key} value={key}>
                    {value}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Tanggal efektif
              <Input
                key={operation}
                type="date"
                required
                name="effective"
                defaultValue={
                  operation === "amend" && !baseline ? c.start : c.today
                }
                readOnly={operation !== "amend" || !baseline}
              />
            </label>
            {Object.entries(labels).map(([field, label]) => (
              <label key={field}>
                {label}
                <Input
                  name={field}
                  type={field === "minimum" ? "number" : "text"}
                  min={1}
                  required
                  maxLength={150}
                  defaultValue={
                    ["reason", "document"].includes(field)
                      ? ""
                      : (baseline?.details[field] ?? "")
                  }
                  readOnly={!!baseline && field === "parent"}
                />
              </label>
            ))}
            {c.commercial && operation === "amend" && (
              <>
                <label>
                  Nilai baru (Rp, opsional)
                  <Input name="amount_idr" type="number" min={0} />
                </label>
                <label>
                  Metode penagihan baru
                  <Input name="billing_method" maxLength={150} />
                </label>
              </>
            )}
            <label>
              <input type="checkbox" name="draft" /> Simpan sebagai draf
            </label>
            <Button disabled={mutation.isPending}>Simpan versi</Button>
          </form>
        </details>
      )}
      {mutation.isError && <p role="alert">{mutation.error.message}</p>}
    </section>
  );
}

export function ContractTerms({
  office,
  name,
}: {
  office: string;
  name: string;
}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button
        size="sm"
        variant="outline"
        aria-label={"Kontrak " + name}
        onClick={() => setOpen(true)}
      >
        Kontrak
      </Button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-w-3xl">
          <DialogHeader>
            <DialogTitle>Kontrak · {name}</DialogTitle>
            <DialogDescription>
              Periksa kebutuhan per tanggal lokal. Setiap perubahan memerlukan
              persetujuan orang lain.
            </DialogDescription>
          </DialogHeader>
          {open && <History office={office} />}
        </DialogContent>
      </Dialog>
    </>
  );
}

function History({ office }: { office: string }) {
  const [day, setDay] = useState("");
  const query = useQuery({
    queryKey: ["contract-terms", office, day],
    gcTime: 0,
    retry: false,
    queryFn: ({ signal }) =>
      api.get<Contract[]>(path + office, {
        signal,
        params: { day: day || undefined },
      }),
  });
  return (
    <>
      <label className="text-sm">
        Tanggal acuan
        <Input
          type="date"
          value={day}
          onChange={(e) => setDay(e.target.value)}
        />
      </label>
      {query.isError ? (
        <p role="alert">
          Kontrak tidak tersedia.{" "}
          <Button variant="outline" onClick={() => query.refetch()}>
            Coba lagi
          </Button>
        </p>
      ) : !query.data || query.isFetching ? (
        <p role="status">Memuat kontrak…</p>
      ) : query.data.length === 0 ? (
        <p>Belum ada kontrak.</p>
      ) : (
        query.data.map((c) => (
          <ContractPanel
            key={[
              c.id,
              c.day,
              c.versions[0]?.version,
              c.versions[0]?.status,
            ].join("-")}
            contract={c}
          />
        ))
      )}
    </>
  );
}
