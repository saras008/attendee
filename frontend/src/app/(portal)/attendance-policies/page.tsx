"use client";

import { useState } from "react";
import Link from "next/link";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AlarmClock, CalendarClock, CheckCircle2, Ellipsis, Hourglass, Plus, Search } from "lucide-react";
import { PageHeader } from "@/components/shared/page-header";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Alert, EmptyState, LoadingBlock } from "@/components/ui/feedback";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { api } from "@/lib/api/client";
import {
  approvals,
  dateLabel,
  expires,
  location,
  root,
  scope,
  scopes,
  states,
  useCatalog,
  verification,
  type Catalog,
  type Version,
} from "./policy";
import { RuleTable } from "./rule-table";
import { Decision, Files, Inbox } from "./workflow";
import { EmergencyPolicies } from "./emergency-policies";
import { Simulation } from "./simulation";

const editor = "/attendance-policies/editor";
const summaries = [
  { key: "active", label: "Aktif", icon: CheckCircle2, tone: "text-emerald-700" },
  { key: "scheduled", label: "Terjadwal", icon: CalendarClock, tone: "text-blue-700" },
  { key: "pending", label: "Menunggu persetujuan", icon: Hourglass, tone: "text-amber-700" },
  { key: "expires", label: "Segera berakhir", icon: AlarmClock, tone: "text-rose-700" },
];

export default function AttendancePoliciesPage() {
  const query = useCatalog();
  if (query.isError) return <Alert variant="destructive">{query.error.message}</Alert>;
  if (!query.data) return <LoadingBlock label="Memuat kebijakan…" />;
  return <Workspace data={query.data} />;
}

function Workspace({ data }: { data: Catalog }) {
  const [tab, setTab] = useState("Daftar Kebijakan");
  const [query, setQuery] = useState("");
  const [level, setLevel] = useState("");
  const [office, setOffice] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<Version>();
  const [compare, setCompare] = useState("");
  const [remove, setRemove] = useState<{ kind: "draft" | "series"; row: Version }>();
  const [removeReason, setRemoveReason] = useState("");
  const [simulation, setSimulation] = useState<Version>();
  const client = useQueryClient();
  function closeRemove() {
    setRemove(undefined);
    setRemoveReason("");
  }
  const discard = useMutation({
    mutationFn: (id: string) => api.delete(root + "/drafts/" + id),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: ["attendance-policies"] });
      closeRemove();
    },
  });
  const discardSeries = useMutation({
    mutationFn: ({ id, reason }: { id: string; reason: string }) =>
      api.delete(root + "/series/" + id, { params: { reason } }),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: ["attendance-policies"] });
      closeRemove();
    },
  });
  const history = tab === "Riwayat Perubahan";
  const current = data.items.filter((v) => !v.historical);
  const expiring = current.filter(
    (v) =>
      !v.office_id &&
      v.legacy &&
      v.state === "active" &&
      v.last_day &&
      !current.some(
        (next) =>
          !next.office_id &&
          next.id !== v.id &&
          next.state === "scheduled" &&
          Date.parse(next.effective_from) <= Date.parse(v.last_day!) + 86400000,
      ),
  );
  function matches(v: Version, key: string) {
    if (key === "pending") return v.approval_status === "pending";
    if (key === "expires") return expires(v, data.today);
    return !key || v.state === key;
  }
  const rows = (history ? data.items : current).filter(
    (v) =>
      matches(v, status) &&
      (!level || scope(v) === level) &&
      (!office || !v.office_id || v.office_id === office) &&
      [v.code, v.name, location(v, data)].join(" ").toLowerCase().includes(query.trim().toLowerCase()),
  );
  const pages = Math.max(1, Math.ceil(rows.length / 10));
  const index = Math.min(page, pages);
  function reset() {
    setPage(1);
    setLevel("");
    setStatus("");
    setQuery("");
    setOffice("");
  }
  const versions = selected
    ? data.items.filter((v) => v.series_id === selected.series_id && v.id !== selected.id)
    : [];
  const previous = versions.find((v) => v.id === compare);
  function details(row: Version, compareVersion = "") {
    setCompare(compareVersion);
    setSelected(row);
  }
  return (
    <div className="space-y-5">
      <PageHeader
        title="Kebijakan Absensi"
        description="Kelola aturan masuk dan pulang menurut lokasi kerja dan jabatan."
        actions={
          data.manage && (
            <Button asChild>
              <Link href={editor}>
                <Plus />
                Buat Kebijakan
              </Link>
            </Button>
          )
        }
      />
      <div className="grid grid-cols-2 overflow-hidden rounded-xl border bg-card lg:grid-cols-4">
        {summaries.map(({ key, label, icon: Icon, tone }) => (
          <button
            key={key}
            aria-pressed={status === key}
            onClick={() => {
              reset();
              setTab("Daftar Kebijakan");
              setStatus(status === key ? "" : key);
            }}
            className={
              "relative flex flex-col items-start border-r border-b p-4 text-left last:border-r-0 hover:bg-slate-50 focus-visible:ring-2 focus-visible:ring-inset lg:border-b-0 " +
              (status === key ? "bg-blue-50 ring-2 ring-inset ring-primary" : "")
            }
          >
            <span className="flex min-h-10 items-start gap-2 text-sm font-medium text-slate-600 sm:min-h-5">
              <Icon className={"size-4 shrink-0 " + tone} />
              {label}
            </span>
            <strong className="mt-2 block text-3xl tabular-nums tracking-tight">
              {current.filter((v) => matches(v, key)).length}
            </strong>
            {key === "expires" && <span className="text-xs text-slate-500">Dalam 30 hari</span>}
          </button>
        ))}
      </div>
      {data.manage && <Files />}
      <Inbox viewer={data.viewer_id} />
      {data.manage &&
        expiring.map((v) => (
          <Alert key={v.id} variant="warning">
            Kebijakan dasar {v.code} berakhir {dateLabel(v.last_day!)} dan belum memiliki pengganti.{" "}
            <Link className="font-medium underline" href={editor + "?from=" + v.id}>
              Siapkan versi baru
            </Link>
          </Alert>
        ))}
      <nav
        aria-label="Tampilan kebijakan"
        className="flex flex-wrap justify-between gap-1 border-b sm:justify-start sm:gap-5"
      >
        {["Daftar Kebijakan", "Simulasi", ...(data.manage ? ["Kebijakan Darurat", "Riwayat Perubahan"] : [])].map((t) => (
          <button
            key={t}
            aria-current={tab === t ? "page" : undefined}
            onClick={() => {
              reset();
              setSimulation(undefined);
              setTab(t);
            }}
            className={
              "border-b-2 px-1 pb-3 text-xs font-semibold sm:text-sm " +
              (tab === t
                ? "border-primary text-primary"
                : "border-transparent text-slate-500 hover:text-slate-900")
            }
          >
            {t}
          </button>
        ))}
      </nav>
      {tab === "Kebijakan Darurat" && data.manage ? (
        <EmergencyPolicies key={data.viewer_id} data={data} />
      ) : tab === "Simulasi" ? (
        <Simulation data={data} initial={simulation} />
      ) : (
        <section className="rounded-xl border bg-card">
          <div className="grid gap-3 p-4 md:grid-cols-2 xl:grid-cols-[2fr_1fr_1fr_1fr_auto]">
            <div className="relative">
              <Search className="absolute left-3 top-2.5 size-4 text-slate-400" />
              <Input
                aria-label="Cari kebijakan"
                className="pl-9"
                placeholder="Cari nama, kode, atau lokasi"
                value={query}
                onChange={(e) => {
                  setQuery(e.target.value);
                  setPage(1);
                }}
              />
            </div>
            <Select
              aria-label="Cakupan"
              value={level}
              onChange={(e) => {
                setLevel(e.target.value);
                setPage(1);
              }}
            >
              <option value="">Semua cakupan</option>
              {["organization", "office", "position"].map((k) => (
                <option key={k} value={k}>
                  {scopes[k]}
                </option>
              ))}
            </Select>
            <Select
              aria-label="Lokasi"
              value={office}
              onChange={(e) => {
                setOffice(e.target.value);
                setPage(1);
              }}
            >
              <option value="">Semua lokasi</option>
              {data.offices.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.name}
                </option>
              ))}
            </Select>
            <Select
              aria-label="Status"
              value={status}
              onChange={(e) => {
                setStatus(e.target.value);
                setPage(1);
              }}
            >
              <option value="">Semua status</option>
              {Object.entries(states).map(([k, label]) => (
                <option key={k} value={k}>
                  {label}
                </option>
              ))}
              <option value="pending">Menunggu persetujuan</option>
              <option value="expires">Segera berakhir</option>
            </Select>
            <Button variant="ghost" onClick={reset}>
              Atur ulang
            </Button>
          </div>
          {rows.length === 0 ? (
            <EmptyState title="Tidak ada kebijakan" description="Periksa filter atau pilih cakupan lain." />
          ) : (
            <table className="block w-full text-left text-sm lg:table">
              <thead className="hidden bg-slate-50 text-xs text-slate-600 lg:table-header-group">
                <tr>
                  {[
                    "Nama dan kode",
                    "Cakupan",
                    history ? "Perubahan" : "Verifikasi",
                    "Masa berlaku",
                    "Status",
                    "Aksi",
                  ].map((t) => (
                    <th className="px-4 py-3" key={t}>
                      {t}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="block divide-y lg:table-row-group">
                {rows.slice((index - 1) * 10, index * 10).map((v) => {
                  const other = data.items.find((o) => o.series_id === v.series_id && o.version < v.version);
                  const editable =
                    !v.historical &&
                    v.state === "draft" &&
                    ["not_submitted", "cancelled", "rejected"].includes(v.approval_status);
                  const seriesRows = data.items.filter((o) => o.series_id === v.series_id);
                  const deleteSeries =
                    editable &&
                    seriesRows.length > 1 &&
                    seriesRows.every(
                      (o) =>
                        !o.legacy &&
                        o.state === "draft" &&
                        ["not_submitted", "cancelled", "rejected"].includes(o.approval_status),
                    );
                  return (
                    <tr
                      key={v.id}
                      className="relative grid gap-2 p-4 hover:bg-slate-50 lg:table-row lg:[&>td]:px-4 lg:[&>td]:py-4"
                    >
                      <td className="max-w-xs break-words pr-10">
                        <button
                          className="text-left font-semibold text-blue-700 hover:underline"
                          onClick={() => details(v)}
                        >
                          {v.name}
                        </button>
                        <p className="text-xs text-slate-500">
                          {v.code} · v{v.version}
                          {v.needs_review ? " · Perlu tinjauan HR" : ""}
                        </p>
                      </td>
                      <td>{location(v, data)}</td>
                      <td className="max-w-xs break-words">
                        {history ? (
                          <>
                            <p>{dateLabel(v.created_at.slice(0, 10))}</p>
                            <span className="text-xs text-slate-500">{v.reason}</span>
                          </>
                        ) : (
                          verification(v.rules)
                        )}
                      </td>
                      <td className="text-xs">
                        {dateLabel(v.effective_from)}
                        <span className="text-slate-500 lg:block">
                          {" "}
                          – {v.last_day ? dateLabel(v.last_day) : "Tanpa batas"}
                        </span>
                      </td>
                      <td>
                        <span
                          className={
                            "inline-block rounded-md px-2 py-1 text-xs font-medium " +
                            (v.historical
                              ? "bg-slate-100"
                              : v.state === "active"
                                ? "bg-emerald-50 text-emerald-800"
                                : "bg-blue-50 text-blue-800")
                          }
                        >
                          {v.historical ? "Riwayat" : states[v.state]}
                        </span>
                        {!v.legacy && (
                          <span className="ml-2 text-xs text-slate-500 lg:ml-0 lg:block">
                            {approvals[v.approval_status]}
                          </span>
                        )}
                      </td>
                      <td className="absolute right-3 top-3 lg:static">
                        <DropdownMenu>
                          <DropdownMenuTrigger asChild>
                            <Button
                              aria-label={"Aksi " + v.code + " v" + v.version}
                              variant="ghost"
                              size="icon"
                            >
                              <Ellipsis />
                            </Button>
                          </DropdownMenuTrigger>
                          <DropdownMenuContent align="end">
                            <DropdownMenuItem onSelect={() => details(v)}>Lihat detail</DropdownMenuItem>
                            {data.manage &&
                              !v.historical &&
                              ((v.state === "draft" &&
                                ["pending", "not_submitted"].includes(v.approval_status)) ||
                                ["ended", "inactive"].includes(v.state)) && (
                                <DropdownMenuItem onSelect={() => details(v)}>
                                  {v.state === "draft" ? "Tinjau penerbitan" : "Arsipkan"}
                                </DropdownMenuItem>
                              )}
                            {other && (
                              <DropdownMenuItem onSelect={() => details(v, other.id)}>
                                Bandingkan versi
                              </DropdownMenuItem>
                            )}
                            {!v.historical && ["draft", "active", "scheduled"].includes(v.state) && (
                              <DropdownMenuItem
                                onSelect={() => {
                                  setSimulation(v);
                                  setTab("Simulasi");
                                }}
                              >
                                Simulasikan
                              </DropdownMenuItem>
                            )}
                            {data.manage && (
                              <>
                                {!v.historical && (v.state !== "draft" || editable) && (
                                  <DropdownMenuItem asChild>
                                    <Link href={editor + "?from=" + v.id}>
                                      {editable ? "Ubah draf" : "Buat versi baru"}
                                    </Link>
                                  </DropdownMenuItem>
                                )}
                                <DropdownMenuItem asChild>
                                  <Link href={editor + "?copy=" + v.id}>Duplikat kebijakan</Link>
                                </DropdownMenuItem>
                                {editable && !deleteSeries && (
                                  <DropdownMenuItem
                                    destructive
                                    onSelect={() => {
                                      discard.reset();
                                      setRemove({ kind: "draft", row: v });
                                    }}
                                  >
                                    Hapus draf
                                  </DropdownMenuItem>
                                )}
                                {deleteSeries && (
                                  <DropdownMenuItem
                                    destructive
                                    onSelect={() => {
                                      discardSeries.reset();
                                      setRemove({ kind: "series", row: v });
                                    }}
                                  >
                                    Hapus kebijakan
                                  </DropdownMenuItem>
                                )}
                              </>
                            )}
                          </DropdownMenuContent>
                        </DropdownMenu>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
          <div className="flex flex-wrap items-center justify-between gap-2 border-t p-4 text-xs text-slate-600">
            <span>
              {rows.length} {history ? "versi" : "kebijakan"}
            </span>
            {pages > 1 && (
              <div className="flex items-center gap-2">
                <Button size="sm" variant="outline" disabled={index === 1} onClick={() => setPage(index - 1)}>
                  Sebelumnya
                </Button>
                {index} / {pages}
                <Button
                  size="sm"
                  variant="outline"
                  disabled={index === pages}
                  onClick={() => setPage(index + 1)}
                >
                  Berikutnya
                </Button>
              </div>
            )}
          </div>
        </section>
      )}
      <Dialog open={Boolean(selected)} onOpenChange={() => setSelected(undefined)}>
        <DialogContent className="max-w-2xl">
          {selected && (
            <>
              <DialogTitle>
                {selected.name} · v{selected.version}
              </DialogTitle>
              <DialogDescription>
                {selected.code} · {location(selected, data)} · {states[selected.state]}
              </DialogDescription>
              {selected.description && <p className="text-sm">{selected.description}</p>}
              {selected.reason && <p className="text-sm">Alasan perubahan — {selected.reason}</p>}
              {versions.length > 0 && (
                <Select
                  aria-label="Bandingkan versi"
                  value={compare}
                  onChange={(e) => setCompare(e.target.value)}
                >
                  <option value="">Tanpa perbandingan</option>
                  {versions.map((v) => (
                    <option key={v.id} value={v.id}>
                      Bandingkan dengan v{v.version}
                    </option>
                  ))}
                </Select>
              )}
              {selected.office_id && (
                <p className="text-xs text-slate-500">
                  Aturan yang tidak ditetapkan mengikuti induk. Lihat hasil lengkap melalui Simulasi.
                </p>
              )}
              {data.manage && <Files row={selected} previous={previous} />}
              {(previous ||
                selected.state !== "draft" ||
                selected.historical ||
                !["pending", "not_submitted"].includes(selected.approval_status)) && (
                <RuleTable rules={selected.rules} previous={previous?.rules} />
              )}
              {data.manage && !previous && (
                <Decision
                  key={selected.id}
                  row={selected}
                  viewer={data.viewer_id}
                  close={() => setSelected(undefined)}
                />
              )}
            </>
          )}
        </DialogContent>
      </Dialog>
      <Dialog open={Boolean(remove)} onOpenChange={closeRemove}>
        <DialogContent>
          {remove?.kind === "series" ? (
            <>
              <DialogTitle>Hapus kebijakan {remove.row.code}?</DialogTitle>
              <DialogDescription>
                {data.items.filter((o) => o.series_id === remove.row.series_id).length} versi draf pada
                seri ini belum pernah berlaku dan akan dihapus permanen. Tindakan ini tidak dapat
                dipulihkan.
              </DialogDescription>
              <label className="block text-sm" htmlFor="policy-delete-reason">
                Alasan penghapusan
                <textarea
                  id="policy-delete-reason"
                  className="mt-1 block w-full rounded-md border p-2"
                  maxLength={500}
                  value={removeReason}
                  onChange={(e) => setRemoveReason(e.target.value)}
                />
              </label>
              {discardSeries.error && (
                <Alert variant="destructive">{discardSeries.error.message}</Alert>
              )}
              <div className="flex justify-end gap-2">
                <Button variant="outline" onClick={closeRemove}>
                  Batal
                </Button>
                <Button
                  variant="destructive"
                  disabled={discardSeries.isPending || !removeReason.trim()}
                  onClick={() =>
                    discardSeries.mutate({
                      id: remove.row.series_id,
                      reason: removeReason.trim(),
                    })
                  }
                >
                  Hapus kebijakan
                </Button>
              </div>
            </>
          ) : (
            <>
              <DialogTitle>
                Hapus draf {remove?.row.code} v{remove?.row.version}?
              </DialogTitle>
              <DialogDescription>
                Versi aktif tetap berlaku. Draf ini tidak dapat dipulihkan.
              </DialogDescription>
              {discard.error && <Alert variant="destructive">{discard.error.message}</Alert>}
              <div className="flex justify-end gap-2">
                <Button variant="outline" onClick={closeRemove}>
                  Batal
                </Button>
                <Button
                  variant="destructive"
                  disabled={discard.isPending}
                  onClick={() => remove && discard.mutate(remove.row.id)}
                >
                  Hapus draf
                </Button>
              </div>
            </>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}
