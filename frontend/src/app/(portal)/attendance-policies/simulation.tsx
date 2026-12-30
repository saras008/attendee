import { useSession } from "@/hooks/use-session";
import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Play } from "lucide-react";
import { Alert, LoadingBlock } from "@/components/ui/feedback";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { api } from "@/lib/api/client";
import { root, type Catalog, type Effective, type Version } from "./policy";
import { RuleTable } from "./rule-table";

type Assignment = {
  id: string;
  employee_id: string;
  name: string;
  position_id: string | null;
  start: string;
  end: string;
};
type Result = Effective & {
  windows: string[];
  timezone: string;
  verdict: string;
  reasons: string[];
  late: number;
};

export function Simulation({ data, initial }: { data: Catalog; initial?: Version }) {
  const [office, setOffice] = useState(initial?.office_id ?? data.offices[0]?.id ?? "");
  const [day, setDay] = useState(
    initial && (initial.effective_from > data.today || (initial.last_day && initial.last_day < data.today))
      ? initial.effective_from
      : data.today,
  );
  const [draft, setDraft] = useState(initial?.state === "draft" ? initial.id : "");
  const { session } = useSession();
  const shifts = useQuery({
    queryKey: [
      "attendance-policies",
      "assignments",
      session?.permissions.organization_id,
      session?.permissions.user_id,
      session?.permissions.roles,
      office,
      day,
    ],
    queryFn: () => api.get<Assignment[]>(root + "/assignments", { params: { office_id: office, day } }),
    enabled: Boolean(office && day),
  });
  return (
    <div className="space-y-5 rounded-xl border bg-card p-5">
      <div>
        <h2 className="font-semibold">Uji aturan pada penugasan</h2>
        <p className="text-sm text-slate-500">
          Simulasi tidak membuat catatan kehadiran. Waktu mengikuti lokasi kerja.
        </p>
      </div>
      <div className="grid gap-4 text-sm sm:grid-cols-3">
        <label>
          Lokasi kerja
          <Select
            value={office}
            onChange={(e) => {
              setOffice(e.target.value);
              setDraft("");
            }}
          >
            {data.offices.map((o) => (
              <option key={o.id} value={o.id}>
                {o.name}
              </option>
            ))}
          </Select>
        </label>
        <label>
          Tanggal bertugas
          <Input type="date" value={day} onChange={(e) => setDay(e.target.value)} />
        </label>
        {data.manage && (
          <label>
            Versi simulasi
            <Select value={draft} onChange={(e) => setDraft(e.target.value)}>
              <option value="">Aturan yang berlaku</option>
              {data.items
                .filter(
                  (v) => !v.historical && v.state === "draft" && (!v.office_id || v.office_id === office),
                )
                .map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.code} v{v.version} · Draf
                  </option>
                ))}
            </Select>
          </label>
        )}
      </div>
      {!office || !day ? (
        <p>Pilih lokasi dan tanggal bertugas.</p>
      ) : shifts.isError ? (
        <Alert variant="destructive">{shifts.error.message}</Alert>
      ) : !shifts.data ? (
        <LoadingBlock label="Memuat penugasan…" />
      ) : (
        <Trial
          key={[office, day, draft].join("-")}
          assignments={shifts.data}
          draft={data.items.find((v) => v.id === draft)}
        />
      )}
    </div>
  );
}

function Trial({ assignments, draft }: { assignments: Assignment[]; draft?: Version }) {
  const options = assignments.filter((a) => !draft?.position_id || a.position_id === draft.position_id);
  const [person, setPerson] = useState("");
  const [id, setId] = useState("");
  const [event, setEvent] = useState("check_in");
  const [time, setTime] = useState("");
  const [distance, setDistance] = useState("0");
  const people = new Map(options.map((o) => [o.employee_id, o.name]));
  const matches = options.filter((a) => a.employee_id === (person || options[0]?.employee_id));
  const selected = matches.find((a) => a.id === id) ?? matches[0];
  const point = time || (event === "check_in" ? selected?.start : selected?.end);
  const run = useMutation({
    mutationFn: () =>
      api.post<Result>(root + "/simulate", {
        assignment_id: selected.id,
        draft_id: draft?.id,
        event_type: event,
        local_time: point,
        distance: Number(distance),
      }),
  });
  if (!selected)
    return <Alert>Tidak ada penugasan yang sesuai. Pilih lokasi, tanggal, atau versi lain.</Alert>;
  const result = run.data;
  return (
    <>
      <form
        className="space-y-4 text-sm"
        onSubmit={(e) => {
          e.preventDefault();
          run.mutate();
        }}
        onChange={() => run.reset()}
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <label>
            Personel
            <Select
              value={selected.employee_id}
              onChange={(e) => {
                setPerson(e.target.value);
                setId("");
                setTime("");
              }}
            >
              {Array.from(people).map(([k, n]) => (
                <option key={k} value={k}>
                  {n}
                </option>
              ))}
            </Select>
          </label>
          <label>
            Penugasan
            <Select
              value={selected.id}
              onChange={(e) => {
                setId(e.target.value);
                setTime("");
              }}
            >
              {matches.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.start.slice(11)} – {a.end.slice(11)}
                  {a.start.slice(0, 10) !== a.end.slice(0, 10) ? " (+1 hari)" : ""}
                </option>
              ))}
            </Select>
          </label>
        </div>
        <div className="grid gap-4 sm:grid-cols-3">
          <label>
            Peristiwa
            <Select
              value={event}
              onChange={(e) => {
                setEvent(e.target.value);
                setTime("");
              }}
            >
              <option value="check_in">Masuk</option>
              <option value="check_out">Pulang</option>
            </Select>
          </label>
          <label>
            Waktu lokal
            <Input required type="datetime-local" value={point} onChange={(e) => setTime(e.target.value)} />
          </label>
          <label>
            Jarak dari lokasi (m)
            <Input
              required
              type="number"
              step="any"
              min={0}
              value={distance}
              onChange={(e) => setDistance(e.target.value)}
            />
          </label>
        </div>
        <Button disabled={run.isPending}>
          <Play />
          Jalankan simulasi
        </Button>
      </form>
      {run.error && <Alert variant="destructive">{run.error.message}</Alert>}
      {result && (
        <section className="space-y-4">
          <div role="status" className="rounded-lg bg-slate-50 p-4 text-sm">
            <strong className="text-lg">{result.verdict}</strong>
            {result.late > 0 && <span> · Terlambat {result.late} menit</span>}
            <p>{result.reasons.join(" · ")}</p>
            <p className="mt-2">
              Masuk {result.windows[0]} – {result.windows[1]} · Batas pulang {result.windows[2]} (
              {result.timezone})
            </p>
            <p className="mt-2 text-xs text-slate-500">
              Perkiraan berdasarkan jarak dan waktu. Verifikasi wajah, perangkat, dan bukti dilakukan saat
              absensi.
            </p>
          </div>
          <RuleTable rules={result.rules} effective={result} />
        </section>
      )}
    </>
  );
}
