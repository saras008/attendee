"use client";
import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { useSession } from "@/hooks/use-session";
import { api } from "@/lib/api/client";
import type { PersonalReport, ReportEntry } from "@/lib/api/types";
import { timestampIn } from "@/lib/timezone";
import { useReportScope } from "./shared";

const table =
  "w-full whitespace-nowrap text-left text-sm [&_th]:bg-muted [&_th]:p-3 [&_td]:p-3 [&_tr]:border-b";
function Decision({ entry: e }: { entry: ReportEntry }) {
  const { session } = useSession();
  const cache = useQueryClient();
  const pending = e.decision === "pending" && !e.stale_decision;
  const max = Math.min(pending ? e.requested ?? 0 : Infinity, e.overtime ?? 0);
  const [minutes, setMinutes] = useState(max);
  const action = useMutation({
    mutationFn: (action: string) =>
      api.post("reports/overtime/" + e.record_id, {
        action,
        minutes: action === "reject" ? 0 : minutes,
      }),
    onSettled: () => cache.invalidateQueries({ queryKey: ["reports"] }),
  });
  const rights = session?.permissions.permissions;
  if (!session || !e.record_id || session.permissions.is_auditor || !e.eligible || e.overlap || !max)
    return <>—</>;
  if (pending && (e.requested_by_me || !e.can_decide || !rights?.["reports.approve"]))
    return <>{e.requested_by_me ? "Perlu pemeriksa lain" : "—"}</>;
  if (!pending && (!e.can_request || !rights?.["reports.personal_detail"])) return <>—</>;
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
          {pending ? "Setujui" : e.stale_decision ? "Ajukan ulang" : "Ajukan"}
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
const services: Record<string, string> = {
  security: "Sekuriti", cleaning: "Kebersihan", manpower: "Tenaga kerja", driver: "Driver",
};
const durationLabels = {
  planned: "Rencana kerja", actual: "Kerja aktual", regular: "Reguler", extra: "Tambahan aktual",
  overtime: "Layak lembur", requested: "Diajukan", approved: "Disetujui", unapproved: "Belum disetujui", payroll: "Payroll",
};
type Duration = keyof typeof durationLabels;
type Totals = Partial<Record<Duration, number>>;

function decisionLabel(entry: ReportEntry) {
  if (entry.overlap) return "Interval tumpang tindih · Perlu diperiksa";
  if (entry.stale_decision) return "Data berubah · Keputusan lama tidak berlaku";
  if (entry.decision === "rejected") return "Ditolak";
  if (entry.decision === "approved") return "Disetujui";
  if (entry.decision === "pending") return "Menunggu";
  if (!entry.eligible) return "Kehadiran belum final";
  return entry.overtime ? "Belum diajukan" : "Tidak memenuhi kebijakan";
}

const rupiah = new Intl.NumberFormat("id-ID", { style: "currency", currency: "IDR", maximumFractionDigits: 0 });

export function Overtime({ data }: { data: PersonalReport }) {
  const scope = useReportScope();
  return <OvertimeTable key={JSON.stringify([scope, data.days])} data={data} />;
}

function OvertimeTable({ data }: { data: PersonalReport }) {
  const [group, setGroup] = useState("detail");
  const payroll = useSession().session?.permissions.permissions["reports.payroll"];
  const [rate, setRate] = useState("");
  const validRate = Number.isInteger(Number(rate)) && Number(rate) > 0 && Number(rate) <= 100000000;
  const estimate = (minutes?: number | null) => validRate && minutes != null
    ? rupiah.format((minutes / 60) * Number(rate)) : "—";
  const fields = (Object.keys(durationLabels) as Duration[]).filter(key => key !== "payroll" || payroll);
  const people = new Map(data.people.map(person => [person.id, person]));
  const rows = data.entries.filter(e => e.extra || e.overtime || e.decision || e.overlap);
  const detail = group === "detail";
  const totals = new Map<string, { label: string; values: Totals }>();
  const records = new Set<string>();
  const service = (entry: ReportEntry) => entry.service_line ?? people.get(entry.person)?.service ?? "—";
  if (!detail) for (const entry of rows) {
    if (entry.overlap || (entry.record_id && records.has(entry.record_id))) continue;
    if (entry.record_id) records.add(entry.record_id);
    const person = people.get(entry.person);
    const line = service(entry);
    const [key, label] = group === "person" ? [entry.person, person ? person.name + " · " + person.number : "—"]
      : group === "office" ? [entry.office_id ?? entry.office ?? "—", entry.office ?? "—"]
        : [line, services[line] ?? line];
    const aggregate = totals.get(key) ?? { label, values: {} as Totals };
    for (const field of fields) {
      if (entry.stale_decision && ["requested", "approved", "payroll"].includes(field)) continue;
      const value = entry[field];
      if (value != null) aggregate.values[field] = (aggregate.values[field] ?? 0) + value;
    }
    totals.set(key, aggregate);
  }

  return <div className="space-y-3">
    <p className="text-sm text-muted-foreground">
      Semua durasi dalam menit untuk penugasan dengan tambahan waktu atau keputusan lembur.
      Rekap mengecualikan interval tumpang tindih dan keputusan kedaluwarsa.
      Payroll hanya memuat lembur yang disetujui pemeriksa lain dan masih memenuhi kebijakan.
    </p>
    <label className="text-sm">Tampilan lembur
      <select className="ml-2 rounded-md border p-2" value={group} onChange={e => setGroup(e.target.value)}>
        <option value="detail">Per penugasan</option><option value="person">Per personel</option>
        <option value="office">Per lokasi</option><option value="service">Per layanan</option>
      </select>
    </label>
    {payroll && <div className="space-y-1 rounded border p-3 text-sm">
      <label>Tarif simulasi per jam (Rp)
        <input type="number" min={1} max={100000000} step={1} autoComplete="off"
          className="ml-2 rounded border p-2" value={rate} onChange={event => setRate(event.target.value)} />
      </label>
      <p>Simulasi memakai menit payroll yang disetujui × tarif per jam ÷ 60. Tarif tidak disimpan dan tidak mengubah penggajian.</p>
      {rate && !validRate && <p role="alert">Masukkan tarif bulat Rp1 hingga Rp100.000.000.</p>}
    </div>}
    {rows.length ? <div className="overflow-x-auto">
      <table className={table}>
        <caption className="sr-only">Lembur dalam menit</caption>
        <thead><tr>
          {(detail ? ["Personel", "Tanggal · shift", "Lokasi · layanan"] : ["Kelompok"]).map(label => <th key={label}>{label}</th>)}
          {fields.map(key => <th key={key}>{durationLabels[key]}</th>)}
          {payroll && validRate && <th>Simulasi biaya</th>}
          {detail && <><th>Status</th><th>Pemeriksa</th><th>Tindakan</th></>}
        </tr></thead>
        <tbody>
          {detail ? rows.map((entry, index) =>
            <tr key={entry.record_id ?? index}>
              <td>{people.get(entry.person)?.name}</td>
              <td>{entry.date} · {entry.shift ?? entry.start?.slice(11) ?? "—"}</td>
              <td>{entry.office || "—"} · {services[service(entry)] ?? service(entry)}</td>
              {fields.map(field => <td key={field}>
                {(field === "payroll" && (entry.overlap || entry.stale_decision)) ? "—" : entry[field] ?? "—"}
              </td>)}
              {payroll && validRate && <td>{estimate(entry.overlap || entry.stale_decision ? null : entry.payroll)}</td>}
              <td>{decisionLabel(entry)}</td><td>{entry.approver ?? "—"}</td>
              <td><Decision key={JSON.stringify([entry.decision, entry.requested, entry.overtime, entry.stale_decision])} entry={entry} /></td>
            </tr>) : [...totals].map(([key, item]) =>
              <tr key={key}><th scope="row">{item.label}</th>
                {fields.map(field => <td key={field}>{item.values[field] ?? "—"}</td>)}
                {payroll && validRate && <td>{estimate(item.values.payroll)}</td>}
              </tr>)}
        </tbody>
      </table>
      {!detail && !totals.size && <p>Tidak ada interval yang bisa dijumlahkan.</p>}
    </div> : <p>Tidak ada lembur pada periode ini.</p>}
  </div>;
}
type Service = {
  productivity?: { task: string; unit: string; conditions: string; accepted: number; target: number; percent: number }[];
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
  v ? timestampIn(zone, { dateStyle: "short" }).format(new Date(v)) : "—";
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
                          ...(g.line === "manpower" ? {
                            Produktivitas: g.productivity?.map(p =>
                              p.task + " (" + p.conditions + ") · " + p.accepted + "/" + p.target + " " + p.unit + " · " + p.percent + "%"
                            ).join(" · ") || "Belum ada hasil terverifikasi",
                          } : {}),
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
