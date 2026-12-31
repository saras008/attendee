import type { LucideIcon } from "lucide-react";

import type { AttendanceRecord } from "@/lib/api/types";

export const number = new Intl.NumberFormat("id-ID");

export const STATUS_OPTIONS: Array<{ value: string; label: string }> = [
  { value: "", label: "Semua Status" },
  { value: "present", label: "Hadir" },
  { value: "late", label: "Terlambat" },
  { value: "absent", label: "Tidak hadir" },
  { value: "pending_review", label: "Perlu tinjauan" },
  { value: "rejected", label: "Ditolak" },
  { value: "corrected", label: "Dikoreksi" },
  { value: "cancelled", label: "Dibatalkan" },
  { value: "confirmed", label: "Hadir tercatat" },
];

export const STATUS_STYLES: Record<string, { label: string; className: string }> = {
  present: { label: "Hadir", className: "bg-emerald-100 text-emerald-800" },
  late: { label: "Terlambat", className: "bg-amber-100 text-amber-800" },
  absent: { label: "Tidak hadir", className: "bg-red-100 text-red-700" },
  pending_review: { label: "Perlu tinjauan", className: "bg-sky-100 text-sky-800" },
  rejected: { label: "Ditolak", className: "bg-slate-200 text-slate-700" },
  corrected: { label: "Dikoreksi", className: "bg-violet-100 text-violet-800" },
  cancelled: { label: "Dibatalkan", className: "bg-slate-100 text-slate-600" },
};

export const VERIFICATION_STYLES: Record<string, { label: string; className: string }> = {
  terverifikasi: { label: "Terverifikasi", className: "bg-emerald-100 text-emerald-800" },
  perlu_tinjauan: { label: "Perlu tinjauan", className: "bg-sky-100 text-sky-800" },
  ditolak: { label: "Ditolak", className: "bg-red-100 text-red-700" },
  bukti_tidak_lengkap: { label: "Bukti tidak lengkap", className: "bg-amber-100 text-amber-800" },
};

export const REASON_LABELS: Record<string, string> = {
  missing_check_out: "Belum check-out",
  outside_geofence: "Absen di luar radius site",
  poor_gps_accuracy: "Akurasi GPS terlalu rendah",
  invalid_gps_evidence: "Bukti lokasi tidak valid",
  no_schedule_assignment: "Tidak ada penugasan karyawan di site",
  schedule_mismatch: "Jadwal tidak sesuai penugasan",
  failed_face_verification: "Verifikasi wajah gagal",
  failed_liveness: "Liveness gagal",
  uncalibrated_biometric_threshold: "Ambang biometrik belum terkalibrasi",
  approved_leave: "Sedang cuti tersetujui",
  rest_day: "Hari istirahat",
};

export { SERVICE_LINE_LABELS } from "@/lib/operational-copy";

export type KpiCard = { label: string; value: number | string | undefined; detail: string; icon: LucideIcon; iconClass: string };
export type AttendanceRow = { record: AttendanceRecord; site: string; shift: string };

export function kpiCard(label: string, value: number | string | undefined, detail: string, icon: LucideIcon, iconClass: string): KpiCard {
  return { label, value, detail, icon, iconClass };
}

export function duration(minutes?: number | null) {
  if (minutes == null) return "—";
  if (minutes < 60) return `${minutes} menit`;
  const remainder = minutes % 60;
  return `${Math.floor(minutes / 60)} jam${remainder ? ` ${remainder} menit` : ""}`;
}

export function initials(name: string | null): string {
  if (!name) return "?";
  return name
    .split(" ")
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .join("");
}

export function verificationStyle(value?: string | null): { label: string; className: string } {
  if (!value) return { label: "—", className: "text-slate-400" };
  return VERIFICATION_STYLES[value] ?? { label: "Belum tersedia", className: "bg-slate-100 text-slate-700" };
}

export function accessDenied(error: unknown) {
  return error != null && typeof error === "object" && "status" in error &&
    (error.status === 401 || error.status === 403 || error.status === 404);
}
