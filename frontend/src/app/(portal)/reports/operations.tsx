"use client";
import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { useSession } from "@/hooks/use-session";
import { api } from "@/lib/api/client";
import type { PersonalReport, ReportEntry } from "@/lib/api/types";
import { useReportScope } from "./shared";

const table =
  "w-full whitespace-nowrap text-left text-sm [&_th]:bg-muted [&_th]:p-3 [&_td]:p-3 [&_tr]:border-b";
function Decision({ entry: e }: { entry: ReportEntry }) {
  const { session } = useSession();
  const cache = useQueryClient();
  const max = Math.min(e.requested ?? Infinity, e.overtime ?? 0);
  const [minutes, setMinutes] = useState(max);
  const action = useMutation({
    mutationFn: (action: string) =>
      api.post("reports/overtime/" + e.record_id, {
        action,
        minutes: action === "reject" ? 0 : minutes,
      }),
    onSuccess: () => cache.invalidateQueries({ queryKey: ["reports"] }),
  });
  const pending = e.decision === "pending";
  if (
    !e.record_id ||
    session?.permissions.is_auditor ||
    (e.decision && !pending) ||
    (pending && !session?.permissions.permissions["reports.approve"]) ||
    (!pending && (!max || !e.eligible))
  )
    return <>—</>;
  return (
    <div className="space-y-1">
      <div className="flex items-center gap-2">
        <input
          aria-label="Menit lembur"
          className="w-20 rounded border bg-background p-2"
          type="number"
          min={1}
          max={max}
          value={minutes}
          onChange={(ev) => setMinutes(Number(ev.target.value))}
        />
        <Button
          size="sm"
          disabled={
            !e.eligible ||
            action.isPending ||
            minutes < 1 ||
            minutes > max ||
            !Number.isInteger(minutes)
          }
          onClick={() => action.mutate(pending ? "approve" : "request")}
        >
          {pending ? "Setujui" : "Ajukan"}
        </Button>
        {pending && (
          <Button
            size="sm"
            variant="outline"
            disabled={action.isPending}
            onClick={() => action.mutate("reject")}
          >
            Tolak
          </Button>
        )}
      </div>
      {action.error && (
        <p role="alert" className="max-w-60 whitespace-normal text-destructive">
          {action.error.message}
        </p>
      )}
    </div>
  );
}
export function Overtime({ data }: { data: PersonalReport }) {
  const payroll =
    useSession().session?.permissions.permissions["reports.payroll"];
  const names = new Map(data.people.map((p) => [p.id, p.name]));
  const rows = data.entries.filter((e) => e.extra || e.overtime || e.decision);
  return (
    <div className="space-y-3">
      <p className="text-sm text-muted-foreground">
        Semua durasi dalam menit. Rekap payroll hanya memuat lembur yang
        disetujui pemeriksa lain dan masih memenuhi kebijakan.
      </p>
      {rows.length ? (
        <div className="overflow-x-auto">
          <table className={table}>
            <thead>
              <tr>
                {[
                  "Personel",
                  "Tanggal · shift",
                  "Aktual tambahan",
                  "Sesuai kebijakan",
                  "Diajukan",
                  "Disetujui",
                  ...(payroll ? ["Payroll"] : []),
                  "Status",
                  "Pemeriksa",
                  "Tindakan",
                ].map((x) => (
                  <th key={x}>{x}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((e) => (
                <tr key={e.record_id}>
                  <td>{names.get(e.person)}</td>
                  <td>
                    {e.date} · {e.shift ?? e.start?.slice(11) ?? "—"}
                  </td>
                  {[
                    e.extra,
                    e.overtime,
                    e.requested,
                    e.approved,
                    ...(payroll ? [e.payroll] : []),
                  ].map((v, i) => (
                    <td key={i}>{v ?? "—"}</td>
                  ))}
                  <td>
                    {e.decision === "approved"
                      ? "Disetujui"
                      : e.decision === "rejected"
                        ? "Ditolak"
                        : e.decision
                          ? "Menunggu"
                          : "Belum diajukan"}
                  </td>
                  <td>{e.approver ?? "—"}</td>
                  <td>
                    <Decision entry={e} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p>Tidak ada lembur pada periode ini.</p>
      )}
    </div>
  );
}
type Service = {
  office: string;
  line: string;
  contract: string | null;
  people: number;
  scheduled: number;
  present: number;
  coverage: number;
  late: number;
  replacements: number;
  additions: number;
  routes: number;
  finalized: number;
  scans: number;
  incidents: number;
  sos: number;
  areas: number;
  checklist: number;
  inspection: number;
  issue: number;
  rework: number;
  completed: number;
  shortfall: number;
  overtime?: number;
};
const labels: Record<string, string> = {
  active: "Aktif",
  completed: "Selesai",
  cancelled: "Dibatalkan",
  assigned: "Dijadwalkan",
  checked_in: "Sudah masuk",
  checked_out: "Sudah pulang",
  missed: "Terlewat",
  pending: "Menunggu",
  not_required: "Tidak diperlukan",
  not_applicable: "Tidak berlaku",
  approved: "Disetujui",
  rejected: "Ditolak",
};
type Bko = {
  id: string;
  zone: string;
  confirmed: string | null;
  can_confirm: boolean;
  name: string;
  kind: string;
  origin: string | null;
  office: string;
  cross: boolean | null;
  replaced: string | null;
  reason: string;
  start: string;
  end: string;
  check_in: string | null;
  check_out: string | null;
  approval: string | null;
  status: string;
  duty: string;
};
function Confirm({ item }: { item: Bko }) {
  const cache = useQueryClient();
  const mutation = useMutation({
    mutationFn: () => api.post("reports/bko/" + item.id + "/confirm"),
    onSuccess: () => cache.invalidateQueries({ queryKey: ["reports"] }),
  });
  if (item.confirmed) return <>Dikonfirmasi</>;
  if (!item.can_confirm) return <>Belum dikonfirmasi</>;
  return (
    <>
      <Button
        size="sm"
        disabled={mutation.isPending}
        onClick={() => mutation.mutate()}
      >
        Konfirmasi
      </Button>
      {mutation.error && <p role="alert">{mutation.error.message}</p>}
    </>
  );
}
const stamp = (v: string | null, zone: string) =>
  v
    ? new Date(v).toLocaleString("id-ID", {
        dateStyle: "short",
        timeStyle: "short",
        timeZone: zone || "Asia/Jakarta",
      })
    : "—";
export function Operations({
  params,
  bko,
}: {
  params: Record<string, string>;
  bko: boolean;
}) {
  const scope = useReportScope();
  const filter = Object.fromEntries(
    Object.entries(params).filter(([k]) =>
      ["date_from", "date_to", "organization_id", "office_id"].includes(k),
    ),
  );
  const query = useQuery({
    queryKey: ["reports", scope, "operations", filter],
    queryFn: () =>
      api.get<{ services: Service[]; bko: Bko[] }>("reports/operations", {
        params: filter,
      }),
  });
  const [line, setLine] = useState("");
  if (query.isError)
    return (
      <p role="alert">
        Gagal memuat laporan.{" "}
        <Button onClick={() => query.refetch()}>Coba lagi</Button>
      </p>
    );
  if (!query.data) return <p>Memuat penugasan…</p>;
  const groups = query.data.services.filter((g) => !line || g.line === line);
  return (
    <div className="space-y-3">
      <p className="text-sm text-muted-foreground">
        Berdasarkan roster untuk periode dan lokasi terpilih, mencakup semua
        status kehadiran. Ekspor di atas menggunakan data kehadiran.
      </p>
      {bko ? (
        <>
          <p className="text-sm">
            Waktu mengikuti zona lokasi tujuan. Persetujuan mengacu pada
            absensi. Status BKO mengikuti penugasan.
          </p>
          {query.data.bko.length ? (
            <div className="overflow-x-auto">
              <table className={table}>
                <thead>
                  <tr>
                    {[
                      "Petugas",
                      "Jenis",
                      "Asal → Tujuan",
                      "Digantikan",
                      "Jadwal",
                      "Aktual",
                      "Status BKO",
                      "Konfirmasi BKO",
                      "Persetujuan absensi",
                      "Alasan",
                    ].map((x) => (
                      <th key={x}>{x}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {query.data.bko.map((b, i) => (
                    <tr key={i}>
                      <td>{b.name}</td>
                      <td>
                        {b.kind}
                        {b.cross ? " · Lintas lokasi" : ""}
                      </td>
                      <td>
                        {b.origin ?? "—"} → {b.office}
                      </td>
                      <td>{b.replaced ?? "—"}</td>
                      <td>
                        {b.zone} · {stamp(b.start, b.zone)} –{" "}
                        {stamp(b.end, b.zone)}
                      </td>
                      <td>
                        {stamp(b.check_in, b.zone)} –{" "}
                        {stamp(b.check_out, b.zone)}
                      </td>
                      <td>
                        {labels[b.status] ?? b.status} ·{" "}
                        {labels[b.duty] ?? b.duty}
                      </td>
                      <td>
                        <Confirm item={b} />
                      </td>
                      <td>{labels[b.approval ?? ""] ?? "—"}</td>
                      <td className="max-w-xs whitespace-normal">{b.reason}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p>Tidak ada penugasan BKO.</p>
          )}
        </>
      ) : (
        <>
          <select
            aria-label="Layanan"
            className="rounded border bg-background p-2 text-sm"
            value={line}
            onChange={(e) => setLine(e.target.value)}
          >
            <option value="">Semua layanan</option>
            <option value="security">Security</option>
            <option value="cleaning">Cleaning</option>
            <option value="manpower">Manpower</option>
            <option value="other">Lainnya</option>
          </select>
          <p className="text-sm text-muted-foreground">
            Pemenuhan dihitung dari kehadiran terverifikasi dibagi jumlah
            penugasan. Target SLA kontrak dan indikator bertanda — belum
            tersedia.
          </p>
          {!groups.length && <p>Tidak ada penugasan.</p>}
          {groups.map((g, i) => (
            <section key={i} className="space-y-3 rounded-xl border p-4">
              <div className="flex flex-wrap justify-between gap-2">
                <h3 className="font-semibold">
                  {g.office} · <span className="capitalize">{g.line}</span>
                </h3>
                <span className="text-sm">Kontrak {g.contract ?? "—"}</span>
              </div>
              <div className="h-2 overflow-hidden rounded-full bg-muted">
                <div
                  className="h-full bg-teal-600"
                  style={{ width: g.coverage + "%" }}
                />
              </div>
              <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-6">
                {Object.entries({
                  Pemenuhan: g.coverage.toLocaleString("id-ID") + "%",
                  "Hadir / tugas": g.present + " / " + g.scheduled,
                  "Personel unik": g.people,
                  Terlambat: g.late,
                  "Belum terpenuhi": g.shortfall ?? g.scheduled - g.present,
                  "BKO pengganti": g.replacements,
                  "BKO tambahan": g.additions,
                  ...(g.line === "security"
                    ? {
                        "Patroli final": g.finalized + " / " + g.routes,
                        "Scan checkpoint": g.scans,
                        Insiden: g.incidents,
                        SOS: g.sos,
                      }
                    : g.line === "cleaning"
                      ? {
                          "Tugas area": g.areas,
                          Checklist: g.checklist,
                          Inspeksi: g.inspection,
                          Temuan: g.issue,
                          "Pekerjaan ulang": g.rework,
                          Penyelesaian: g.completed + " / " + g.areas,
                        }
                      : {
                          Produktivitas: "—",
                          ...(g.overtime != null
                            ? { "Lembur (menit)": g.overtime }
                            : {}),
                        }),
                }).map(([k, v]) => (
                  <div key={k}>
                    <dt className="text-xs text-muted-foreground">{k}</dt>
                    <dd className="font-semibold tabular-nums">{v}</dd>
                  </div>
                ))}
              </dl>
            </section>
          ))}
        </>
      )}
    </div>
  );
}
