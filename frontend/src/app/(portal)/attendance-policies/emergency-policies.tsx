import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { api } from "@/lib/api/client";
import { formatWindow, siteInstant, resolveTimeZone, zoneLabel } from "@/lib/timezone";
import type { Catalog } from "./policy";

const path = "admin/attendance-emergency-policies";
type Site = Catalog["offices"][number];
type Proposal = {
  office_id: string;
  starts_at: string;
  ends_at: string;
  extra_minutes: number;
  reason: string;
  evidence: string;
};
type Rule = Proposal & {
  id: string;
  submitted_by_me: boolean;
  status: "pending" | "approved" | "rejected";
};
type Decision = { id: string; decision: "approve" | "reject" };
const states = { pending: "Menunggu persetujuan", approved: "Disetujui", rejected: "Ditolak" };

export function EmergencyPolicies({ data }: { data: Catalog }) {
  const [id, setId] = useState("");
  if (!data.manage) return null;
  const office = data.offices.find(site => site.id === id);
  return (
    <section className="space-y-4 rounded-xl border bg-card p-4 text-sm">
      <h2 className="text-lg font-semibold">Perpanjangan batas masuk dan pulang</h2>
      <p>Periode darurat maksimal 24 jam. Perpanjangan memerlukan persetujuan administrator lain.
        Aturan lokasi dan identitas tetap berlaku. Catatan sebelumnya tetap tersimpan.</p>
      <label className="grid max-w-md gap-1 font-medium">Lokasi terdampak
        <Select value={office?.id ?? ""} onChange={event => setId(event.target.value)}>
          <option value="">Pilih lokasi</option>
          {data.offices.map(site => <option key={site.id} value={site.id}>{site.name}</option>)}
        </Select>
      </label>
      {office && (office.timezone && resolveTimeZone(office.timezone) === office.timezone
        ? <OfficeRules key={office.id} office={office} viewer={data.viewer_id} />
        : <p role="alert">Zona waktu lokasi belum valid. Periksa pengaturan lokasi.</p>)}
    </section>
  );
}

function OfficeRules({ office, viewer }: { office: Site; viewer: string }) {
  const client = useQueryClient();
  const key = ["emergency-policies", viewer, office.id];
  const zone = office.timezone;
  const [invalid, setInvalid] = useState("");
  const [confirmation, setConfirmation] = useState<Decision | null>(null);
  const history = useQuery({
    queryKey: key,
    queryFn: () => api.get<Rule[]>(path, { params: { office_id: office.id } }),
    retry: false,
    gcTime: 0,
    refetchInterval: 30_000,
  });
  const mutation = useMutation({
    mutationFn: (input: Proposal | Decision) => "decision" in input
      ? api.post<Rule>(path + "/" + input.id + "/decision", { decision: input.decision })
      : api.post<Rule>(path, input),
    onSettled: async () => {
      setConfirmation(null);
      await Promise.all([
        client.invalidateQueries({ queryKey: key }),
        client.invalidateQueries({ queryKey: ["attendance-policies", "notices", viewer] }),
      ]);
    },
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (mutation.isPending) return;
    const form = event.currentTarget;
    const values = new FormData(form);
    const read = (name: string) => String(values.get(name) ?? "").trim();
    const start = siteInstant(read("start"), zone);
    const end = siteInstant(read("end"), zone);
    const extra = Number(read("extra"));
    const reason = read("reason");
    const evidence = read("evidence");
    mutation.reset();
    if (start == null || end == null) return setInvalid("Pilih waktu yang valid dan tidak ambigu di lokasi.");
    if (end <= start || end - start > 86_400_000 || end <= Date.now()) {
      return setInvalid("Waktu selesai harus setelah mulai, belum lewat dan berjarak maksimal 24 jam.");
    }
    if (!Number.isInteger(extra) || extra < 1 || extra > 120) return setInvalid("Masukkan 1–120 menit penuh.");
    if ([reason, evidence].some(text => text.length < 10 || text.length > 500)) {
      return setInvalid("Alasan dan referensi bukti masing-masing harus 10–500 karakter.");
    }
    setInvalid("");
    mutation.mutate({
      office_id: office.id, starts_at: new Date(start).toISOString(), ends_at: new Date(end).toISOString(),
      extra_minutes: extra, reason, evidence,
    }, { onSuccess: () => form.reset() });
  }

  const confirming = confirmation && history.data?.some(rule =>
    rule.id === confirmation.id && rule.status === "pending" && !rule.submitted_by_me
  ) ? confirmation : null;
  const active = office.status === "active";
  const error = mutation.error;
  const status = error && "status" in error ? error.status : undefined;
  return (
    <>
      <p className="font-medium">Waktu lokasi · {zoneLabel(zone)} ({zone})</p>
      {history.isError ? <p role="alert">Pengajuan tidak dapat dimuat. Periksa akses lokasi.</p> :
        history.isPending ? <p role="status">Memuat pengajuan…</p> :
        <>
          {active ? (
            <form noValidate onSubmit={submit}>
              <fieldset disabled={mutation.isPending || !!confirming} className="grid gap-3 sm:grid-cols-2">
                <label>Mulai<Input type="datetime-local" name="start" required /></label>
                <label>Selesai<Input type="datetime-local" name="end" required /></label>
                <label className="sm:col-span-2">Tambahan waktu (1–120 menit)
                  <Input className="max-w-44" type="number" min={1} max={120} name="extra" required />
                </label>
                <label>Alasan gangguan
                  <textarea className="mt-1 block w-full rounded-md border p-2" required minLength={10} maxLength={500} name="reason" />
                </label>
                <label>Referensi bukti
                  <textarea className="mt-1 block w-full rounded-md border p-2" required minLength={10} maxLength={500} name="evidence" />
                </label>
                <p className="text-xs text-muted-foreground sm:col-span-2">Gunakan 10–500 karakter per isian. Cantumkan nomor laporan atau referensi insiden tanpa data pribadi.</p>
                <Button type="submit" className="justify-self-start">Ajukan perpanjangan</Button>
              </fieldset>
            </form>
          ) : <p role="status">Lokasi tidak aktif. Pengajuan baru dan persetujuan dinonaktifkan.</p>}
          {invalid && <p role="alert">{invalid}</p>}
          {error && <p role="alert">{status === 409
            ? "Status atau periode berubah atau bertumpang tindih. Periksa daftar terbaru."
            : status === 403 ? "Keputusan memerlukan administrator lain yang berwenang."
            : "Perubahan belum terkonfirmasi. Periksa daftar terbaru sebelum mencoba kembali."}</p>}
          {mutation.isSuccess && <p role="status">Status pengajuan · {states[mutation.data.status]}</p>}
          <h3 className="border-t pt-4 font-semibold">Riwayat pengajuan lokasi</h3>
          {!history.data.length && <p>Belum ada pengajuan di lokasi ini.</p>}
          {history.data.map(rule => (
            <article className="space-y-2 rounded-lg border p-3" key={rule.id}>
              <h4 className="font-semibold">{states[rule.status]} · {rule.extra_minutes} menit</h4>
              <p>{formatWindow(rule.starts_at, rule.ends_at, zone)} {zoneLabel(zone)}</p>
              <p className="break-words">Alasan · {rule.reason}</p>
              <p className="break-words">Bukti · {rule.evidence}</p>
              {rule.status === "pending" && (rule.submitted_by_me
                ? <p>Menunggu keputusan administrator lain.</p>
                : confirming?.id === rule.id ? (
                  <div className="flex flex-wrap items-center gap-2">
                    <p>{confirming.decision === "approve" ? "Setujui" : "Tolak"} perpanjangan di {office.name}?</p>
                    <Button disabled={mutation.isPending} onClick={() => mutation.mutate(confirming)}>Konfirmasi keputusan</Button>
                    <Button disabled={mutation.isPending} variant="outline" onClick={() => setConfirmation(null)}>Batal</Button>
                  </div>
                ) : (
                  <div className="flex gap-2">
                    <Button disabled={!active || !!confirming || mutation.isPending || Date.parse(rule.ends_at) <= history.dataUpdatedAt}
                      onClick={() => setConfirmation({ id: rule.id, decision: "approve" })}>Setujui</Button>
                    <Button disabled={!!confirming || mutation.isPending} variant="outline"
                      onClick={() => setConfirmation({ id: rule.id, decision: "reject" })}>Tolak</Button>
                  </div>
                ))}
            </article>
          ))}
        </>}
    </>
  );
}
