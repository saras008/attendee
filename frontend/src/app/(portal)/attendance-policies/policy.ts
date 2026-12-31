import { useQuery } from "@tanstack/react-query";
import { useSession } from "@/hooks/use-session";
import { api } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";

export const root = endpoints.attendancePolicies.list;
export type Rules = Record<string, boolean | number | string>;
export type Option = { id: string; name: string };
export type Draft = {
  name: string;
  code: string;
  description: string | null;
  reason: string;
  office_id: string | null;
  position_id: string | null;
  effective_from: string;
  effective_until: string | null;
  rules: Rules;
};
export type Version = Draft & {
  id: string;
  series_id: string;
  version: number;
  approval_status: string;
  workflow?: { submitted_by?: string; note?: string } | null;
  legacy: boolean;
  needs_review: boolean;
  historical: boolean;
  state: string;
  last_day: string | null;
  created_at: string;
};
export type Catalog = {
  today: string;
  manage: boolean;
  viewer_id: string;
  items: Version[];
  offices: (Option & { timezone: string; status: string })[];
  positions: Option[];
  defaults: Rules;
};
export type Effective = {
  rules: Rules;
  sources: Record<string, { scope: string; code?: string; version?: number }>;
};
export type Impact = {
  before: Effective;
  after: Effective;
  parent: Effective;
  risks: string[];
  conflicts: string[];
  missing_base: boolean;
  offices: string[];
  employees: number;
  shifts: number;
};
export const states: Record<string, string> = {
  active: "Aktif",
  scheduled: "Terjadwal",
  draft: "Draf",
  ended: "Berakhir",
  inactive: "Nonaktif",
  archived: "Diarsipkan",
};
export const approvals: Record<string, string> = {
  not_submitted: "Belum diajukan",
  pending: "Menunggu persetujuan",
  approved: "Disetujui",
  rejected: "Ditolak",
  cancelled: "Dibatalkan",
};
export const scopes: Record<string, string> = {
  organization: "Organisasi",
  office: "Lokasi",
  position: "Lokasi dan jabatan",
  legacy_office: "Pengaturan lokasi lama",
  shift: "Shift",
};
export const fields: Record<string, [string, number, number?, number?, string?]> = {
  geofence_required: ["Validasi lokasi", 1],
  outside_geofence_action: ["Di luar radius", 1],
  geofence_radius_meters: ["Radius absensi", 1, 1, 10000, "m"],
  max_gps_accuracy_meters: ["Akurasi GPS maksimum", 1, 1, undefined, "m"],
  max_gps_age_seconds: ["Usia data GPS maksimum", 1, 1, undefined, "detik"],
  detect_mock_location: ["Deteksi lokasi palsu", 1],
  biometric_required: ["Pencocokan wajah", 2],
  liveness_required: ["Pemeriksaan keaktifan wajah", 2],
  allowed_early_checkin_minutes: ["Masuk sebelum shift", 3, 0, 1440, "menit"],
  allowed_late_checkin_minutes: ["Masuk setelah awal shift", 3, 0, 1440, "menit"],
  grace_period_minutes: ["Toleransi keterlambatan", 3, 0, 1440, "menit"],
  early_checkout_grace_minutes: ["Toleransi pulang awal", 3, 0, 1440, "menit"],
  allowed_late_checkout_minutes: ["Pulang setelah akhir shift", 3, 0, 1440, "menit"],
  overtime_enabled: ["Perhitungan lembur", 3],
  overtime_minimum_minutes: ["Ambang minimum lembur", 3, 0, 1440, "menit"],
  maximum_daily_work_minutes: ["Maksimum kerja harian", 3, 1, 1440, "menit"],
  allow_multiple_breaks: ["Istirahat lebih dari sekali", 3],
  maximum_break_minutes: ["Batas istirahat", 3, 0, 1440, "menit"],
  allow_unscheduled_attendance: ["Ajukan kehadiran tanpa jadwal (wajib wajah dan radius lokasi)", 3],
  allow_offline_submission: ["Absensi luring", 4],
  offline_window_minutes: ["Batas sinkronisasi", 4, 1, 1440, "menit"],
  require_supervisor_approval: ["Persetujuan supervisor", 4],
  require_hr_approval: ["Persetujuan HR", 4],
};
export function useCatalog() {
  const { session } = useSession();
  return useQuery({
    queryKey: [
      "attendance-policies",
      "catalog",
      session?.permissions.organization_id,
      session?.permissions.user_id,
      session?.permissions.roles,
    ],
    queryFn: () => api.get<Catalog>(root + "/catalog"),
    enabled: Boolean(session),
  });
}
export const scope = (item: Draft) =>
  item.position_id ? "position" : item.office_id ? "office" : "organization";
export function location(item: Draft, data: Catalog) {
  if (!item.office_id) return "Seluruh organisasi";
  const site = data.offices.find((o) => o.id === item.office_id)?.name ?? "Lokasi tidak aktif";
  return item.position_id
    ? site + " · " + (data.positions.find((p) => p.id === item.position_id)?.name ?? "Jabatan tidak aktif")
    : site;
}
export const dateLabel = (day: string) =>
  new Intl.DateTimeFormat("id-ID", { day: "numeric", month: "short", year: "numeric" }).format(
    new Date(day + "T12:00:00"),
  );
export function expires(item: Version, today: string) {
  return (
    item.state === "active" && item.last_day && Date.parse(item.last_day) - Date.parse(today) <= 30 * 86400000
  );
}
export function display(key: string, value?: Rules[string]) {
  if (value == null) return "—";
  if (typeof value === "boolean") return value ? "Ya" : "Tidak";
  if (typeof value === "number") return value + " " + (fields[key]?.[4] ?? "");
  return value === "reject" ? "Tolak" : value === "review" ? "Tinjau" : value;
}
export function source(effective: Effective, key: string) {
  const input = effective.sources[key];
  return input
    ? [scopes[input.scope], input.code, input.version ? "v" + input.version : ""].filter(Boolean).join(" · ")
    : "—";
}
export function verification(rules: Rules) {
  if (rules.biometric_required == null) return "Ikuti induk";
  if (!rules.biometric_required) return "Swafoto";
  if (rules.liveness_required == null) return "Wajah · keaktifan ikut induk";
  return rules.liveness_required ? "Wajah + keaktifan" : "Wajah";
}
