"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Pagination } from "@/components/shared/pagination";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api/client";
import type { Paginated } from "@/lib/api/types";
import { timestampIn, zoneLabel } from "@/lib/timezone";
import { STATUS_LABELS } from "@/lib/operational-copy";
import { REASON_LABELS, accessDenied, verificationStyle } from "./model";
import {
  correctionsPath, DecisionForm, pendingPath, reviewRoot, useReviewAction, type ReviewAction,
} from "./review-decision";
import { BulkReview } from "./bulk-review";
import { TimeCorrection, type VersionedRecord } from "./time-correction";

type ReviewFlags = {
  can_decide: boolean;
  requires_hr: boolean;
  clarification: string | null;
  review_version: string;
};
type Pending = VersionedRecord & ReviewFlags & {
  emergency_review?: { submitted_by_me: boolean; reason: string; evidence: string } | null;
};
type Correction = ReviewFlags & {
  id: string;
  attendance_record_id: string;
  employee_name: string | null;
  attendance_date: string;
  roster_assignment_id: string | null;
  office_timezone: string;
  submitted_by_me: boolean;
  original_check_in: string;
  original_check_out: string | null;
  actual_check_in: string | null;
  actual_check_out: string | null;
  reason: string;
  evidence: string;
  status?: string;
  reviewed_at?: string | null;
  rejection_reason?: string | null;
  created_at?: string;
  impact?: { actual_work_minutes: number; late_minutes: number; early_departure_minutes: number; overtime_minutes: number } | null;
};
type Props = {
  scope: string;
  initialRecord: string | null;
  employeeId?: string | null;
  canCorrect: boolean;
  close: () => void;
};
const options = { retry: false, refetchOnWindowFocus: false, gcTime: 0 } as const;
const card = "space-y-3 rounded-lg border bg-white p-4 text-sm";

function times(zone?: string | null) {
  const formatter = timestampIn(zone);
  return (at?: string | null) => at ? formatter.format(new Date(at)) : "Belum tercatat";
}

function RecordSummary({ record }: { record: VersionedRecord }) {
  const time = times(record.office_timezone);
  return (
    <div className="space-y-1">
      <h3 className="font-semibold">{record.employee_name} · {record.employee_number}</h3>
      <p>{[record.office_name, record.post_name, record.shift_name, record.attendance_date, zoneLabel(record.office_timezone)].filter(Boolean).join(" · ")}</p>
      <p>Masuk · {time(record.actual_check_in)}</p>
      <p>Pulang · {time(record.actual_check_out)}</p>
      <p>Verifikasi · {verificationStyle(record.verification_status).label}</p>
      {!!record.exception_codes?.length && <p>{record.exception_codes.map(code => REASON_LABELS[code] ?? "Pengecualian kehadiran").join(" · ")}</p>}
    </div>
  );
}

function ReviewControls({ item, self, action, correction }: {
  item: ReviewFlags & { id: string };
  self: boolean;
  action: ReviewAction;
  correction?: boolean;
}) {
  return <>
    {item.clarification && <p className="break-words">Permintaan kelengkapan · {item.clarification}</p>}
    {item.requires_hr && <p>Memerlukan keputusan HR independen.</p>}
    {self ? <p>Anda tidak dapat memutuskan pengajuan sendiri.</p> :
      !item.can_decide || !item.review_version ? <p>Menunggu peninjau lain yang berwenang.</p> :
        <DecisionForm key={item.review_version} action={action} id={item.id} version={item.review_version} correction={correction} />}
  </>;
}

function Revision({ item, action }: { item: Correction; action: ReviewAction }) {
  const time = times(item.office_timezone);
  return <article className={card}>
    <h3 className="font-semibold">{item.employee_name} · {item.attendance_date} · {zoneLabel(item.office_timezone)}</h3>
    {item.roster_assignment_id && <p className="break-all text-xs">Penugasan · {item.roster_assignment_id}</p>}
    {item.created_at && <p>Diajukan · {time(item.created_at)}</p>}
    <p>Masuk semula · {time(item.original_check_in)}</p>
    <p>Pulang semula · {time(item.original_check_out)}</p>
    {item.actual_check_in && <p>Usulan masuk · {time(item.actual_check_in)}</p>}
    {item.actual_check_out && <p>Usulan pulang · {time(item.actual_check_out)}</p>}
    <p className="break-words">Alasan · {item.reason}</p>
    <p className="break-words">Referensi bukti · {item.evidence}</p>
    {item.impact && <p>Hasil hitung ulang (menit) · Kerja {item.impact.actual_work_minutes} · Terlambat {item.impact.late_minutes} · Pulang awal {item.impact.early_departure_minutes} · Lembur {item.impact.overtime_minutes}</p>}
    {item.rejection_reason && <p>Alasan penolakan · {item.rejection_reason}</p>}
    {item.status && item.status !== "pending" ?
      <p>{STATUS_LABELS[item.status] ?? "Selesai"}{item.reviewed_at && " · " + time(item.reviewed_at)}</p> :
      <ReviewControls item={item} self={item.submitted_by_me} action={action} correction />}
  </article>;
}

export function ReviewQueue({ scope, initialRecord, employeeId, canCorrect, close }: Props) {
  const [bulk, setBulk] = useState(false);
  const [recordId, setRecordId] = useState(initialRecord);
  const [corrections, setCorrections] = useState(false);
  const [page, setPage] = useState(1);
  const { notice, mutation, clear } = useReviewAction();
  const key = ["review-queue", scope];
  const byRecord = recordId ? `${reviewRoot}/${recordId}` : "";
  const current = useQuery({
    ...options,
    queryKey: [...key, "record", recordId],
    enabled: !!recordId,
    queryFn: () => api.get<VersionedRecord>(byRecord),
  });
  const pending = useQuery({
    ...options,
    queryKey: [...key, "pending", recordId, page],
    enabled: !corrections && !bulk,
    queryFn: () => api.get<Paginated<Pending>>(pendingPath, {
      params: { page, page_size: 20, record_id: recordId || undefined },
    }),
  });
  const requests = useQuery({
    ...options,
    queryKey: [...key, "corrections", page],
    enabled: corrections && canCorrect,
    queryFn: () => api.get<Paginated<Correction>>(correctionsPath, { params: { page, page_size: 20 } }),
  });
  const history = useQuery({
    ...options,
    queryKey: [...key, "history", recordId],
    enabled: !!recordId && canCorrect,
    queryFn: () => api.get<Correction[]>(byRecord + "/time-corrections"),
  });

  const list = corrections ? requests : pending;
  const focused = !!recordId;
  const waiting = list.isPending || (focused && (current.isPending || (canCorrect && history.isPending)));
  const error = list.error ?? (focused && (current.error ?? (canCorrect && history.error)));
  const record = focused && current.data?.id === recordId ? current.data : undefined;
  const revisions = history.data?.filter(item => item.attendance_record_id === recordId) ?? [];
  const items = pending.data?.items.filter(item => !focused || item.id === recordId) ?? [];
  const locked = mutation.isPending;
  function showQueue(revisions: boolean) {
    clear();
    setPage(1);
    setRecordId(null);
    setCorrections(revisions);
  }
  if (bulk) return <BulkReview key={scope} scope={scope} close={() => setBulk(false)} />;
  return (
    <section aria-label="Antrean tinjauan kehadiran" className="space-y-4">
      <h2 className="text-xl font-semibold">Antrean tinjauan kehadiran</h2>
      <p className="text-sm">{focused ? "Penugasan terpilih" : "Semua tanggal dan lokasi dalam lingkup peninjauan Anda"}</p>
      <div className="flex flex-wrap gap-2">
        <Button variant="outline" disabled={locked} onClick={close}>Kembali ke catatan</Button>
        <Button variant={!focused && !corrections ? "default" : "outline"} disabled={locked} onClick={() => showQueue(false)}>Validasi kehadiran</Button>
        {!focused && !corrections && <Button variant="outline" disabled={locked} onClick={() => { clear(); setBulk(true); }}>Gangguan bersama</Button>}
        {canCorrect && <Button variant={corrections ? "default" : "outline"} disabled={locked} onClick={() => showQueue(true)}>Koreksi waktu</Button>}
      </div>
      {notice && <p role={mutation.isError ? "alert" : "status"}>{notice}</p>}
      {waiting ? <p role="status">Memuat antrean…</p> : error || (focused && !record) ?
        <p role="alert">{accessDenied(error) ? "Akses peninjauan tidak tersedia." : "Antrean tidak dapat dimuat. Buka kembali untuk mencoba lagi."}</p> :
        <>
          {!corrections && items.map(item => (
            <article key={item.id} className={card}>
              <RecordSummary record={item} />
              {item.emergency_review && <p className="break-words">Pengajuan darurat · {item.emergency_review.reason} · {item.emergency_review.evidence}</p>}
              <ReviewControls item={item} self={item.employee_id === employeeId || !!item.emergency_review?.submitted_by_me} action={mutation} />
              {canCorrect && !focused && <Button disabled={locked} variant="outline" onClick={() => {
                clear(); setPage(1); setRecordId(item.id);
              }}>Lihat riwayat dan koreksi</Button>}
            </article>
          ))}
          {corrections && requests.data?.items.map(item => <Revision key={item.id} item={item} action={mutation} />)}
          {record && !items.length && <article className={card}><RecordSummary record={record} />
            <p>Tidak ada validasi kehadiran tertunda untuk catatan ini.</p>
          </article>}
          {record && canCorrect && <>
            {revisions.length > 0 && <h3 className="font-semibold">Riwayat koreksi waktu</h3>}
            {revisions.map(item => <Revision key={item.id} item={item} action={mutation} />)}
            {!items.length && record.employee_id !== employeeId && record.actual_check_in &&
              ["present", "late", "corrected"].includes(record.attendance_status) &&
              !record.assignment_review_required && record.approval_status !== "pending" && record.check_out_status !== "pending_review" &&
              !revisions.some(item => item.status === "pending") &&
              <article className={card}>
                {!record.actual_check_out && record.checkout_deadline && Date.parse(record.checkout_deadline) >= current.dataUpdatedAt
                  ? <p>Batas absen pulang belum terlewati.</p>
                  : <TimeCorrection key={record.review_version} record={record} action={mutation} />}
              </article>}
          </>}
          {!focused && <>
            {!list.data?.items.length && <p>Tidak ada pengajuan di halaman ini.</p>}
            <Pagination page={page} result={list.data} onPageChange={next => { if (!locked) { clear(); setPage(next); } }} />
          </>}
        </>}
    </section>
  );
}
