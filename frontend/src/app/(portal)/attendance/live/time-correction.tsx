import { type FormEvent, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { AttendanceRecord } from "@/lib/api/types";
import { localInput, resolveTimeZone, siteInstant, timestampIn, zoneLabel } from "@/lib/timezone";
import { reviewRoot, type ReviewAction } from "./review-decision";

export type VersionedRecord = AttendanceRecord & { review_version: string; assignment_review_required?: boolean; checkout_deadline?: string | null };

export function TimeCorrection({ record, action }: { record: VersionedRecord; action: ReviewAction }) {
  const [error, setError] = useState("");
  const [proposal, setProposal] = useState<Record<string, string> | null>(null);
  const zone = record.office_timezone;
  const originalIn = record.actual_check_in;
  const originalOut = record.actual_check_out;
  if (!zone || resolveTimeZone(zone) !== zone || !originalIn || !record.review_version) {
    return <p role="status">Periksa zona lokasi, waktu masuk dan versi catatan sebelum mengajukan koreksi.</p>;
  }
  const clock = timestampIn(zone);
  const start = localInput(originalIn, zone);
  const end = originalOut ? localInput(originalOut, zone) : "";

  function preview(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!zone || !originalIn) return;
    const form = new FormData(event.currentTarget);
    const read = (name: string) => String(form.get(name) ?? "").trim();
    const reason = read("reason");
    const evidence = read("evidence");
    const from = read("start");
    const to = read("end");
    if (from === start && to === end) return setError("Ubah waktu masuk atau pulang terlebih dahulu.");
    const incoming = from === start ? Date.parse(originalIn) : siteInstant(from, zone);
    const outgoing = to === end && originalOut ? Date.parse(originalOut) : to ? siteInstant(to, zone) : null;
    if (incoming == null || outgoing == null || outgoing <= incoming || outgoing > Date.now()) {
      return setError("Gunakan waktu lokasi yang valid. Waktu pulang harus setelah waktu masuk dan tidak di masa depan.");
    }
    if ([reason, evidence].some(text => text.length < 5 || text.length > 500)) {
      return setError("Alasan dan referensi bukti masing-masing wajib 5–500 karakter.");
    }
    setError("");
    setProposal({
      ...(from !== start && { actual_check_in: new Date(incoming).toISOString() }),
      ...(to !== end && outgoing != null && { actual_check_out: new Date(outgoing).toISOString() }),
      reason, evidence,
    });
  }

  return (
    <form className="space-y-3" onSubmit={preview} noValidate>
      <h3 className="font-semibold">Ajukan koreksi waktu · {zoneLabel(zone)}</h3>
      <fieldset className="grid gap-3 sm:grid-cols-2" disabled={!!proposal || action.isPending}>
        <label>Usulan masuk<Input type="datetime-local" defaultValue={start} name="start" /></label>
        <label>Usulan pulang<Input type="datetime-local" defaultValue={end} name="end" /></label>
        <label>Alasan koreksi<textarea className="block w-full rounded border p-2" maxLength={500} name="reason" /></label>
        <label>Referensi bukti<textarea className="block w-full rounded border p-2" maxLength={500} name="evidence" /></label>
      </fieldset>
      {error && <p role="alert">{error}</p>}
      {proposal ? <>
        {proposal.actual_check_in && <p>Masuk yang diajukan · {clock.format(new Date(proposal.actual_check_in))}</p>}
        {proposal.actual_check_out && <p>Pulang yang diajukan · {clock.format(new Date(proposal.actual_check_out))}</p>}
        <p>{proposal.actual_check_in || originalOut ? "Perubahan waktu tercatat memerlukan persetujuan HR independen." : "Pengajuan memerlukan peninjau lain yang berwenang."}</p>
        <div className="flex flex-wrap gap-2">
          <Button type="button" disabled={action.isPending} onClick={() => action.mutate({
            path: `${reviewRoot}/${record.id}/time-corrections`,
            payload: { ...proposal, original_check_in: originalIn, original_check_out: originalOut, review_version: record.review_version },
            success: "Koreksi diajukan untuk persetujuan independen.",
          }, { onSettled: () => setProposal(null) })}>Kirim koreksi</Button>
          <Button type="button" variant="outline" disabled={action.isPending} onClick={() => setProposal(null)}>Ubah usulan</Button>
        </div>
      </> : <Button type="submit" disabled={action.isPending}>Periksa usulan</Button>}
    </form>
  );
}
