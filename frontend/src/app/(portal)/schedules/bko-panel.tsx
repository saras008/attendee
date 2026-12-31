import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Alert } from "@/components/ui/feedback";
import { Select } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api/client";
import { formatClock, localDateIn, timestampIn, zoneLabel } from "@/lib/timezone";
import { minutesLabel } from "./calendar-period";
import { ReliefEditor } from "./relief-editor";
import { ReviewDecision } from "./review-decision";

type Props = { canRelieve?: boolean; canRequest: boolean; scope: string; office: string; date: string; zone: string };
type Window = { planned_start: string; planned_end: string };
type Assignment = Window & {
  id: string; shift_id: string | null; employee_id: string; employee_name: string; status: string;
};
type Plan = Window & {
  office_id: string; post_id: string; duty_date: string; shift_id: string | null;
  assignment_id: string | null; replaces_employee_id: string | null;
};
type Impact = { cross_site: boolean; overtime_minutes: number; origin_minutes: number; origin_name?: string };
type Candidate = Impact & { employee_id: string; employee_name: string; priority: number; reserve: boolean };
type Stage = keyof typeof stages;
type Request = Window & Impact & {
  id: string; office_name: string; office_timezone: string; post_name: string; duty_date: string;
  kind: "replacement" | "additional"; emergency: boolean; employee_name: string; reason: string;
  status: Stage; can_decide: boolean; created_at: string; needed_delta: number;
  history: { stage: Stage; approved: boolean; reason: string; decided_at: string; response_seconds: number }[];
};
const stages = {
  origin: "Persetujuan lokasi asal", destination: "Persetujuan lokasi tujuan", overtime: "Persetujuan lembur",
  emergency: "Persetujuan pejabat piket", review: "Tinjauan setelah kejadian", active: "Aktif", rejected: "Ditolak",
};
const priority = ["", "Cadangan setempat", "Tersedia setempat", "Cadangan lintas lokasi", "Tersedia lintas lokasi", "Memerlukan lembur"];
const requestsUrl = "roster/bko/requests";

function hours(window: Window, zone: string) {
  const next = localDateIn(zone, new Date(window.planned_start)) !== localDateIn(zone, new Date(window.planned_end));
  return `${formatClock(window.planned_start, zone)}–${formatClock(window.planned_end, zone)}${next ? " +1" : ""} ${zoneLabel(zone)}`;
}

function impact(item: Impact) {
  return [
    item.cross_site ? "Lintas lokasi · " + (item.origin_name || "Lokasi lain") : "Lokasi yang sama",
    "Jam asal " + minutesLabel(item.origin_minutes),
    "Potensi lembur " + minutesLabel(item.overtime_minutes),
  ].join(" · ");
}

export function BkoPanel(props: Props) {
  const [open, setOpen] = useState(false);
  return <section className="space-y-3 rounded-lg border bg-white p-4 text-sm">
    <button type="button" className="w-full text-left text-base font-semibold" aria-expanded={open}
      onClick={() => setOpen(!open)}>Pengganti dan BKO {open ? "−" : "+"}</button>
    {open && <Workspace {...props} />}
  </section>;
}

function Workspace({ canRelieve, canRequest, scope, office, date, zone }: Props) {
  const client = useQueryClient();
  const [day, setDay] = useState(date);
  const [post, setPost] = useState("");
  const [mode, setMode] = useState("replacement");
  const additional = mode === "additional";
  const relief = mode === "relief";
  const [target, setTarget] = useState("");
  const [feedback, setFeedback] = useState("");
  const posts = useQuery({
    queryKey: ["bko", scope, office, "posts"], enabled: canRequest,
    queryFn: () => api.get<{ id: string; name: string; service_line: string }[]>("roster/posts",
      { params: { office_id: office, status: "active" } }),
  });
  const destinations = posts.isSuccess ? posts.data.filter(p => p.service_line !== "driver") : [];
  const validPost = destinations.some(p => p.id === post);
  const params = { office_id: office, duty_date: day };
  const assignments = useQuery({
    queryKey: ["bko", scope, office, "assignments", post, day],
    enabled: validPost && !!day && !additional,
    queryFn: () => api.get<Assignment[]>("roster/assignments", { params: { ...params, post_id: post } }),
  });
  const shifts = useQuery({
    queryKey: ["bko", scope, office, "shifts", day],
    enabled: validPost && !!day && additional,
    queryFn: () => api.get<(Window & { id: string; label: string })[]>("roster/bko/shifts", { params }),
  });
  const requests = useQuery({
    queryKey: ["bko", scope, office, "requests"],
    queryFn: () => api.get<Request[]>(requestsUrl, { params: { office_id: office } }),
    retry: false, gcTime: 0, staleTime: 0,
  });
  const refresh = async () => {
    await Promise.all(["bko", "shift-matrix", "driver-roster"].map(key => client.invalidateQueries({ queryKey: [key] })));
  };
  const decision = useMutation({
    mutationFn: ({ request, approved, reason }: { request: Request; approved: boolean; reason: string }) =>
      api.post<Request>(`${requestsUrl}/${request.id}/decision`, { expected_status: request.status, approved, reason }),
    onSuccess: result => setFeedback("Keputusan tercatat · " + stages[result.status]),
    onSettled: refresh,
  });
  const duties = assignments.isSuccess ? assignments.data.filter(a => relief ? ["checked_in", "checked_out", "completed"].includes(a.status) : a.status === "assigned") : [];
  const templates = shifts.isSuccess ? shifts.data : [];
  const duty = !additional ? duties.find(item => item.id === target) : undefined;
  const template = additional ? templates.find(item => item.id === target) : undefined;
  const window = duty ?? template;
  const plan: Plan | undefined = !relief && window && validPost && day ? {
    ...params, post_id: post, shift_id: duty?.shift_id ?? template?.id ?? null,
    assignment_id: duty?.id ?? null, replaces_employee_id: duty?.employee_id ?? null,
    planned_start: window.planned_start, planned_end: window.planned_end,
  } : undefined;
  const source = additional ? shifts : assignments;
  const submit = useMutation({
    mutationFn: (payload: Plan & { emergency: boolean; replacement_employee_id: string; reason: string; idempotency_key: string }) =>
      api.post<Request>(requestsUrl, { ...payload, kind: payload.assignment_id ? "replacement" : "additional" }),
    onSuccess: result => {
      setTarget("");
      setFeedback("Pengajuan tercatat · " + stages[result.status]);
    },
    onSettled: refresh,
  });
  const busy = submit.isPending || decision.isPending;
  function reset() {
    setTarget("");
    setFeedback("");
    submit.reset();
  }
  return <>
    {canRequest && <fieldset className="space-y-3" disabled={busy}>
      <div className="grid gap-2 sm:grid-cols-3">
        <label>Jenis BKO
          <Select value={mode}
            onChange={e => { setMode(e.target.value); reset(); }}>
            <option value="replacement">Pengganti · Kebutuhan tetap</option>
            <option value="additional">Tambahan · Kebutuhan +1</option>
            {canRelieve && <option value="relief">Pergantian tengah shift · Kebutuhan tetap</option>}
          </Select>
        </label>
        <label>Tanggal tugas BKO
          <input type="date" className="block w-full rounded-md border p-1.5" value={day}
            onChange={e => { setDay(e.target.value); reset(); }} />
        </label>
        <label>Pos tujuan BKO
          <Select value={post} onChange={e => { setPost(e.target.value); reset(); }}>
            <option value="">Pilih pos aktif</option>
            {destinations.map(p => <option key={p.id} value={p.id}>{p.name} · {p.service_line}</option>)}
          </Select>
        </label>
      </div>
      {posts.isError && <Alert variant="destructive">Pos tujuan gagal dimuat.</Alert>}
      {validPost && !!day && <>
        {source.isError && <Alert variant="destructive">Pilihan penugasan gagal dimuat.</Alert>}
        {source.isLoading && <p>Memuat penugasan…</p>}
        {source.isSuccess && <Select aria-label={additional ? "Template lokasi tujuan" : "Penugasan yang diganti"}
          value={target} onChange={e => { reset(); setTarget(e.target.value); }}>
          <option value="">{additional ? "Pilih template lokasi tujuan" : relief ? "Pilih petugas yang sudah masuk" : "Pilih penugasan yang belum dimulai"}</option>
          {additional ? templates.map(t => <option key={t.id} value={t.id}>{t.label}</option>)
            : duties.map(d => <option key={d.id} value={d.id}>{d.employee_name} · {hours(d, zone)}</option>)}
        </Select>}
        {source.isSuccess && !(additional ? templates : duties).length && <p>Tidak ada pilihan yang tersedia.</p>}
      </>}
      {canRelieve && relief && duty && <ReliefEditor key={duty.id} duty={duty} scope={scope}
        zone={zone} day={day} office={office} line={destinations.find(p => p.id === post)?.service_line ?? ""} />}
      {plan && <Candidates key={JSON.stringify(plan)} scope={scope} zone={zone} plan={plan}
        busy={busy || source.isFetching || posts.isFetching} submit={submit.mutate} />}
      {submit.isError && <Alert variant="destructive">{submit.error.message}</Alert>}
    </fieldset>}
    {feedback && <Alert variant="info">{feedback}</Alert>}
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h3 className="font-semibold">Pengajuan lokasi ini · Maksimal 100 terbaru</h3>
      <Button size="sm" variant="outline" disabled={busy || requests.isFetching} onClick={() => requests.refetch()}>Perbarui BKO</Button>
    </div>
    {decision.isError && <Alert variant="destructive">{decision.error.message}</Alert>}
    {requests.isError && <Alert variant="destructive">Pengajuan BKO gagal dimuat.</Alert>}
    {requests.isSuccess && !requests.data.length && <p>Belum ada pengajuan.</p>}
    {requests.isSuccess && requests.data.map(item => {
      const tz = item.office_timezone || zone;
      const review = item.status === "review";
      return <article key={item.id + item.status} className="space-y-2 rounded-md border p-3">
        <h4 className="font-semibold">{item.employee_name} · {item.kind === "replacement" ? "Pengganti" : "Tambahan"}
          {item.emergency && " · Darurat"} · {stages[item.status]}</h4>
        <p>{item.office_name} · {item.post_name} · {item.duty_date} · {hours(item, tz)} · {item.needed_delta ? "Kebutuhan +1" : "Kebutuhan tetap"}</p>
        <p>{impact(item)}</p>
        <p>Diajukan {timestampIn(tz).format(new Date(item.created_at))} · {item.reason}</p>
        {item.history.map((action, index) => <p key={index}>
          {stages[action.stage]} · {action.approved ? "Disetujui" : "Ditolak"} · {timestampIn(tz).format(new Date(action.decided_at))} · {action.response_seconds} detik sejak diajukan · {action.reason}
        </p>)}
        {item.can_decide && !["active", "rejected"].includes(item.status) && <ReviewDecision
          approveLabel={review ? "Catat tinjauan" : "Setujui tahap ini"} reviewOnly={review}
          busy={busy || requests.isFetching} maxLength={500}
          submit={(approved, reason) => { setFeedback(""); decision.mutate({ request: item, approved, reason }); }} />}
      </article>;
    })}
  </>;
}

function Candidates({ plan, scope, zone, busy, submit }: {
  plan: Plan; scope: string; zone: string; busy: boolean;
  submit: (payload: Plan & { emergency: boolean; replacement_employee_id: string; reason: string; idempotency_key: string }) => void;
}) {
  const [employee, setEmployee] = useState("");
  const [emergency, setEmergency] = useState(false);
  const [reason, setReason] = useState("");
  const request = useRef<{ signature: string; id: string } | null>(null);
  const query = useQuery({
    queryKey: ["bko", scope, "candidates", plan],
    queryFn: () => api.post<Candidate[]>("roster/bko/candidates", plan),
    retry: false, gcTime: 0, staleTime: 0,
  });
  const candidates = query.isSuccess ? [...query.data].sort((a, b) => a.priority - b.priority) : [];
  const chosen = candidates.find(item => item.employee_id === employee);
  return <div className="space-y-2 rounded-md bg-slate-50 p-3">
    <p>{plan.duty_date} · {hours(plan, zone)} · {plan.assignment_id ? "Mewarisi jam dan kebutuhan penugasan semula." : "Menambah satu kebutuhan di lokasi tujuan."}</p>
    {query.isLoading && <p>Memeriksa kandidat…</p>}
    {query.isError && <Alert variant="destructive">{query.error.message}</Alert>}
    {query.isSuccess && !candidates.length && <p>Tidak ada kandidat yang memenuhi syarat untuk waktu ini.</p>}
    {!!candidates.length && <>
      <Select aria-label="Kandidat BKO" value={chosen?.employee_id ?? ""} disabled={busy || query.isFetching}
        onChange={e => setEmployee(e.target.value)}>
        <option value="">Pilih kandidat sesuai prioritas</option>
        {candidates.map(c => <option key={c.employee_id} value={c.employee_id}>
          {c.priority} · {c.employee_name} · {priority[c.priority]}{c.origin_name && " · " + c.origin_name}
        </option>)}
      </Select>
      {chosen && <p>{impact(chosen)}</p>}
      {chosen?.cross_site && <p>Periksa dampak pada lokasi asal. Persetujuan asal mendahului persetujuan tujuan.</p>}
      <label className="flex items-center gap-2">
        <input type="checkbox" checked={emergency} onChange={e => setEmergency(e.target.checked)} />
        Darurat · Perlu persetujuan pejabat piket dan tinjauan setelah kejadian
      </label>
      <Textarea aria-label="Alasan BKO" value={reason} maxLength={500} placeholder="Alasan penugasan (3–500 karakter)"
        onChange={e => setReason(e.target.value)} />
      <Button disabled={!chosen || busy || query.isFetching || reason.trim().length < 3} onClick={() => {
        const signature = JSON.stringify([employee, emergency, reason.trim()]);
        if (request.current?.signature !== signature) request.current = { signature, id: crypto.randomUUID() };
        submit({ ...plan, replacement_employee_id: employee, emergency, reason: reason.trim(), idempotency_key: request.current.id });
      }}>Ajukan BKO</Button>
    </>}
  </div>;
}

// A duty officer can review BKO requests without permission to edit the matrix.
export function BkoOfficeSelector({ scope, canRequest }: Pick<Props, "scope" | "canRequest">) {
  const [selected, setSelected] = useState("");
  const offices = useQuery({
    queryKey: ["bko", scope, "offices"],
    queryFn: () => api.get<{ id: string; name: string; timezone: string }[]>("roster/bko/offices"),
  });
  if (offices.isError) return <Alert variant="destructive">Lokasi BKO gagal dimuat.</Alert>;
  const office = offices.data?.find(item => item.id === selected) ?? offices.data?.[0];
  if (!office) return null;
  return <section className="space-y-2">
    <Select aria-label="Lokasi pengajuan BKO" value={office.id} onChange={e => setSelected(e.target.value)}>
      {offices.data?.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
    </Select>
    <BkoPanel key={office.id} scope={scope} office={office.id} zone={office.timezone}
      date={localDateIn(office.timezone)} canRequest={canRequest} />
  </section>;
}
