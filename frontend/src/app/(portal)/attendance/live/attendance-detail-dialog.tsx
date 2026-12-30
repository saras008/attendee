"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { api } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import type { AttendanceRecord } from "@/lib/api/types";
import { DEFAULT_TIMEZONE, timestampIn } from "@/lib/timezone";

import { duration, REASON_LABELS, STATUS_STYLES, verificationStyle } from "./model";

const detailTime = timestampIn(DEFAULT_TIMEZONE);

export function AttendanceDetailDialog({
  detail,
  onClose,
  officeNames,
}: {
  detail: AttendanceRecord | null;
  onClose: () => void;
  officeNames: Map<string, string>;
}) {
  const attempts = useQuery({
    queryKey: ["attendance-attempts", detail?.id],
    enabled: Boolean(detail),
    queryFn: () => api.get<AttendanceRecord[]>(`${endpoints.attendance.records}/${detail!.id}/attempts`),
  });

  const locationAudit = useQuery({
    queryKey: ["attendance-location-audit", detail?.id],
    enabled: Boolean(detail),
    queryFn: () => api.get<{
      attempts: NonNullable<AttendanceRecord["location_review"]>[];
      decisions: { id: string; decision: string; comments: string | null; approval_level: string; approver_name?: string | null; created_at: string }[];
    }>(`${endpoints.attendance.records}/${detail!.id}/location-audit`),
  });

  return (
    <Dialog open={detail !== null} onOpenChange={(open) => { if (!open) onClose(); }}>
      {detail && (
        <DialogContent className="max-h-[85vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>Detail catatan absensi</DialogTitle>
            <DialogDescription>{detail.employee_name ?? "Karyawan"} · {detail.attendance_date ?? "—"}</DialogDescription>
          </DialogHeader>
          <dl className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-2 text-sm">
            <div className="contents"><dt>Status</dt><dd>{STATUS_STYLES[detail.attendance_status]?.label ?? detail.attendance_status}</dd></div>
            <div className="contents"><dt>Verifikasi</dt><dd>{verificationStyle(detail.verification_status).label}</dd></div>
            {[
              ["Jadwal masuk", detail.scheduled_check_in],
              ["Jadwal pulang", detail.scheduled_check_out],
              ["Masuk aktual", detail.actual_check_in],
              ["Pulang aktual", detail.actual_check_out],
            ].map(([label, time]) => (
              <div key={label} className="contents"><dt>{label}</dt><dd>{time ? detailTime.format(new Date(time)) : "—"}</dd></div>
            ))}
          </dl>
          <dl className="mt-3 grid grid-cols-[1fr_auto] gap-x-4 gap-y-2 text-sm">
            {[
              ["Toleransi jam pulang", detail.applied_grace_minutes],
              ["Istirahat yang diperhitungkan", detail.applied_break_minutes],
              ["Target kerja", detail.target_work_minutes],
              ["Durasi kerja bersih", detail.actual_check_out && !["rejected", "cancelled"].includes(detail.attendance_status) ? detail.actual_work_minutes : null],
              ["Pulang lebih awal", detail.actual_check_out && detail.attendance_status !== "rejected" ? detail.early_departure_minutes : null],
              ["Kurang durasi", detail.work_shortfall_minutes],
            ].map(([label, minutes]) => (
              <div key={label} className="contents"><dt>{label}</dt><dd>{duration(minutes as number | null | undefined)}</dd></div>
            ))}
          </dl>
          {detail.location_review && <section className="space-y-1 rounded border p-3 text-sm">
            <h3 className="font-semibold">Percobaan lokasi terakhir</h3>
            <p>{detail.location_review.event_type === "check_out" ? "Absen pulang" : "Absen masuk"}
              {" · "}{detailTime.format(new Date(detail.location_review.attempted_at))}</p>
            <p>{detail.office_name ?? officeNames.get(detail.office_id)}{detail.shift_name && ` · ${detail.shift_name}`}</p>
            <p>Jarak {detail.location_review.distance_meters != null ? `${Math.round(detail.location_review.distance_meters)} m` : "—"}
              {" · "}Radius {detail.location_review.allowed_radius_meters ?? "—"} m
              {" · "}Akurasi GPS {detail.location_review.gps_accuracy_meters ?? "—"} m</p>
            {detail.location_review.employee_reason && <p>Alasan staf · {detail.location_review.employee_reason}</p>}
            {detail.location_review.decision === "rejected" && <p>Percobaan lokasi ditolak.</p>}
          </section>}
          {detail.latest_review_decision && <p className="text-sm">
            Keputusan terakhir · {detail.latest_review_decision === "approved" ? "Disetujui" : "Ditolak"}
            {detail.latest_review_comments && ` · ${detail.latest_review_comments}`}
          </p>}
          {(detail.approval_status === "pending" || detail.attendance_status === "pending_review") && <section className="rounded border border-slate-200 bg-slate-50 p-3 text-sm">
            <p>Catatan ini hanya dipantau di sini; persetujuan dan koreksi dicatat pada alur terpisah yang berwenang.</p>
            <Link className="mt-2 inline-flex font-medium text-blue-700 hover:underline" href="/leave">Buka alur persetujuan</Link>
          </section>}
          {(locationAudit.data?.attempts.length || locationAudit.data?.decisions.length) ? <details className="rounded border p-2 text-sm">
            <summary className="cursor-pointer font-medium">Riwayat pengecualian dan review</summary>
            <ul className="mt-2 space-y-2">
              {locationAudit.data.attempts.map((item, index) => <li key={`${item.attempted_at}-${index}`}>
                {detailTime.format(new Date(item.attempted_at))} · {item.event_type === "check_out" ? "Pulang" : "Masuk"}
                {item.policy_action && ` · Kebijakan ${item.policy_action === "reject" ? "Tolak langsung" : "Ajukan review"}`}
                {item.decision && ` · ${item.decision === "approved" ? "Disetujui" : "Ditolak"}`}
                {item.employee_reason && ` · ${item.employee_reason}`}
              </li>)}
              {locationAudit.data.decisions.map((item) => <li key={item.id}>
                {detailTime.format(new Date(item.created_at))} · {item.decision === "approved" ? "Disetujui" : "Ditolak"}
                {item.approver_name && ` · ${item.approver_name}`}
                {item.comments && ` · ${item.comments}`}
              </li>)}
            </ul>
          </details> : null}
          {locationAudit.isError && <p className="text-sm text-muted-foreground">Riwayat pengecualian gagal dimuat.</p>}
          <section className="space-y-2">
            <h3 className="text-sm font-semibold">Percobaan ditolak</h3>
            {attempts.isPending ? <p className="text-sm">Memuat riwayat…</p> :
              attempts.isError ? <p className="text-sm">Riwayat gagal dimuat.</p> :
              attempts.data?.length ? (
                <ul className="max-h-40 space-y-2 overflow-y-auto text-sm">
                  {attempts.data.map((record) => (
                    <li key={record.id}>{detailTime.format(new Date(record.occurred_at))}
                      {record.exception_codes?.length ? ` · ${record.exception_codes.map((code) => REASON_LABELS[code] ?? code).join(", ")}` : ""}
                    </li>
                  ))}
                </ul>
              ) : <p className="text-sm text-slate-500">Tidak ada percobaan ditolak lainnya.</p>}
          </section>
        </DialogContent>
      )}
    </Dialog>
  );
}
