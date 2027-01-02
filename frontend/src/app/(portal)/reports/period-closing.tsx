"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api/client";
import { useReportScope } from "./shared";

const labels: Record<string, string> = {
  open: "Terbuka",
  reconciling: "Dalam rekonsiliasi",
  submitted: "Menunggu persetujuan",
  approved: "Disetujui",
  locked: "Terkunci",
  revision_requested: "Menunggu revisi",
  archived: "Arsip",
  cancelled: "Dibatalkan",
  create: "Buat periode",
  reconcile: "Periksa selisih",
  submit: "Ajukan",
  approve: "Setujui",
  lock: "Kunci periode",
  return: "Kembalikan",
  cancel: "Batalkan periode",
  revise: "Ajukan revisi",
  reject: "Tolak revisi",
  reopen: "Setujui pembukaan kembali",
};
type Period = {
  id: string;
  kind: "payroll" | "billing";
  contract_id: string | null;
  start: string;
  end: string;
  deadline: string;
  version: number;
  revision: number;
  state: string;
  actions: string[];
  blockers: string[];
  summary: {
    people: number;
    days: number;
    assignments: number;
    minutes: number;
    approved_overtime: number;
  } | null;
  history: Array<{
    name: string;
    action: string;
    at: string;
    note: string;
    impact?: string;
  }>;
};
type List = { items: Period[]; contracts: { id: string; label: string }[] };
const field = "min-w-0 rounded-lg border bg-background px-3 py-2";
const path = "reports/periods";

export function PeriodClosing({
  office,
  start,
  end,
}: {
  office: string;
  start: string;
  end: string;
}) {
  const scope = useReportScope();
  const cache = useQueryClient();
  const [contract, setContract] = useState("");
  const [deadline, setDeadline] = useState(end);
  const [selected, setSelected] = useState("");
  const [reason, setReason] = useState("");
  const [impact, setImpact] = useState("");
  const [confirm, setConfirm] = useState("");
  const list = useQuery({
    queryKey: ["reports", scope, "periods", office],
    queryFn: () => api.get<List>(path, { params: { office_id: office } }),
  });
  const period =
    list.data?.items.find((p) => p.id === selected) ?? list.data?.items[0];
  function clear() {
    setReason("");
    setImpact("");
    setConfirm("");
  }
  const save = useMutation({
    mutationFn: (action: string) =>
      action === "create"
        ? api.post<Period>(path, {
            office_id: office,
            kind: contract ? "billing" : "payroll",
            contract_id: contract || null,
            start,
            end,
            deadline,
          })
        : api.post<Period>(path + "/" + period?.id, {
            action,
            version: period?.version,
            reason,
            impact,
          }),
    onSuccess: async (p) => {
      clear();
      setSelected(p.id);
      await cache.invalidateQueries({ queryKey: ["reports", scope] });
    },
  });
  if (list.isError)
    return (
      <p role="alert">
        Periode tidak tersedia.{" "}
        <button type="button" onClick={() => void list.refetch()}>
          Coba lagi
        </button>
      </p>
    );
  if (!list.data) return <p role="status">Memuat periode…</p>;
  const data = list.data;
  const busy = save.isPending || list.isFetching;
  const title = (p: Period) =>
    p.kind === "payroll"
      ? "Payroll organisasi"
      : "Billing · " +
        (data.contracts.find((c) => c.id === p.contract_id)?.label ??
          p.contract_id);
  return (
    <section className="space-y-3 rounded-xl border bg-card p-4">
      <h2 className="font-semibold">Penutupan dasar kehadiran</h2>
      <p>
        Rentang dokumen {start} – {end}. Payroll mencakup seluruh lokasi
        organisasi. Billing mengikuti satu kontrak. Nilai uang dihitung
        terpisah.
      </p>
      <div className="flex flex-wrap items-end gap-2">
        <label className="grid min-w-0 gap-1">
          Lingkup periode
          <select
            className={field}
            value={contract}
            onChange={(e) => setContract(e.target.value)}
          >
            <option value="">Payroll organisasi</option>
            {data.contracts.map((c) => (
              <option value={c.id} key={c.id}>
                Billing · {c.label}
              </option>
            ))}
          </select>
        </label>
        <label className="grid gap-1">
          Tenggat
          <input
            type="date"
            className={field}
            min={end}
            value={deadline}
            onChange={(e) => setDeadline(e.target.value)}
          />
        </label>
        <Button
          disabled={
            busy ||
            !start ||
            !end ||
            start > end ||
            deadline < end ||
            (!!contract && !data.contracts.some((c) => c.id === contract))
          }
          onClick={() => save.mutate("create")}
        >
          Buat periode
        </Button>
      </div>
      {period && (
        <>
          <label className="grid gap-1">
            Riwayat periode
            <select
              className={field}
              value={period.id}
              disabled={busy}
              onChange={(e) => {
                clear();
                save.reset();
                setSelected(e.target.value);
              }}
            >
              {data.items.map((p) => (
                <option key={p.id} value={p.id}>
                  {title(p)} · {p.start} – {p.end} · R{p.revision} ·{" "}
                  {labels[p.state]}
                </option>
              ))}
            </select>
          </label>
          <p>
            {labels[period.state]} · Tenggat {period.deadline}
          </p>
          {period.summary && (
            <p>
              {period.summary.people} personel · {period.summary.days} hari
              orang · {period.summary.assignments} catatan ·{" "}
              {period.summary.minutes} menit kerja ·{" "}
              {period.summary.approved_overtime} menit lembur disetujui
            </p>
          )}
          {period.blockers.map((b) => (
            <p key={b} className="text-destructive">
              {b}
            </p>
          ))}
          <details>
            <summary>Riwayat keputusan</summary>
            {period.history.map((h, i) => (
              <p key={i}>
                {new Date(h.at).toLocaleString("id-ID")} · {h.name} ·{" "}
                {labels[h.action]} {h.note}{" "}
                {h.impact && " · Dampak " + h.impact}
              </p>
            ))}
          </details>
          {period.actions.length > 0 && (
            <div className="flex flex-wrap items-end gap-2">
              <label className="grid gap-1">
                Alasan
                <input
                  className={field}
                  maxLength={300}
                  value={reason}
                  onChange={(e) => {
                    setReason(e.target.value);
                    setConfirm("");
                  }}
                />
              </label>
              <label className="grid gap-1">
                Dampak
                <input
                  className={field}
                  maxLength={300}
                  value={impact}
                  onChange={(e) => {
                    setImpact(e.target.value);
                    setConfirm("");
                  }}
                />
              </label>
              {period.actions.map((action) => {
                const key = [period.id, period.version, action].join("-");
                return (
                  <Button
                    key={key}
                    variant="outline"
                    disabled={busy || !reason.trim() || !impact.trim()}
                    onClick={() =>
                      confirm === key ? save.mutate(action) : setConfirm(key)
                    }
                  >
                    {confirm === key ? "Konfirmasi · " : ""}
                    {labels[action]}
                  </Button>
                );
              })}
            </div>
          )}
        </>
      )}
      {save.error && (
        <p role="alert">
          {save.error.message}{" "}
          <button
            type="button"
            onClick={() => {
              setConfirm("");
              void list.refetch();
            }}
          >
            Muat ulang
          </button>
        </p>
      )}
    </section>
  );
}
