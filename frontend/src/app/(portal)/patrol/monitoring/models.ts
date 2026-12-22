import type { PatrolRouteAssignment } from "@/lib/api/types";

export const flags = {
  vacant: "Belum ditugaskan", late: "Terlambat mulai", skipped: "Checkpoint terlewat",
  reassigned: "Pergantian petugas", needs_review: "Perlu finalisasi",
};
export const statuses = {
  completed: "Difinalisasi", vacant: "Belum ditugaskan", needs_review: "Perlu finalisasi",
  waiting: "Menunggu scan pertama", active: "Berlangsung", scheduled: "Terjadwal", unknown: "Jam belum tercatat",
};
export type Flag = keyof typeof flags;
export type Round = PatrolRouteAssignment & {
  office_name: string; timezone: string; shift_name: string | null; first_scan_at: string | null;
  finalized_by_name: string | null; status: keyof typeof statuses; exceptions: Flag[];
};
export type Scan = {
  id: string; office_name: string; timezone: string; scanned_at: string; after_duty_date: boolean;
  checkpoint_name: string; checkpoint_code: string; employee_name: string; finding_status: string;
  verification_status?: string;
  geofence_status: string; distance_meters: number | null; note: string | null;
  incident_status: "open" | "in_progress" | "resolved" | null;
  photo_url?: string | null;
  has_photo?: boolean;
  incident_priority: "normal" | "urgent" | null;
};
export function siteTime(value: string | null, timeZone: string) {
  if (!value) return "—";
  const date = new Date(value);
  const options = { dateStyle: "medium", timeStyle: "short" } as const;
  try {
    return new Intl.DateTimeFormat("id-ID", { ...options, timeZone }).format(date);
  } catch (error) {
    if (!(error instanceof RangeError)) throw error;
    return new Intl.DateTimeFormat("id-ID", { ...options, timeZone: "Asia/Jakarta" }).format(date);
  }
}
