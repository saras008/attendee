const FIELD_LABELS: Record<string, string> = {
  checkpoint_id: "Checkpoint",
  checkpoint_name: "Nama checkpoint",
  checkpoint_code: "Kode checkpoint",
  route_id: "Rute",
  route_name: "Nama rute",
  route_code: "Kode rute",
  employee_id: "Karyawan",
  employee_name: "Nama Security",
  employee_number: "Nomor karyawan",
  office_id: "Site",
  organization_id: "Organisasi",
  duty_date: "Tanggal tugas",
  reason: "Alasan",
  note: "Catatan",
};

const VALUE_LABELS: Record<string, string> = {
  access_blocked: "Akses lokasi terhalang",
  not_scanned: "Belum dipindai",
  safety: "Pertimbangan keselamatan",
  other: "Alasan lain",
  approved: "Disetujui",
  rejected: "Ditolak",
  cancelled: "Dibatalkan",
  pending: "Menunggu",
  active: "Aktif",
  inactive: "Nonaktif",
  archived: "Diarsipkan",
};

export function formatField(key: string) {
  return FIELD_LABELS[key] ?? key.replace(/[_-]/g, " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}

export function formatAuditValue(value: unknown, referenceLabels?: Record<string, string> | null): string {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "string") return referenceLabels?.[value] ?? VALUE_LABELS[value] ?? value;
  if (typeof value === "boolean") return value ? "Ya" : "Tidak";
  if (Array.isArray(value)) return value.map((item) => formatAuditValue(item, referenceLabels)).join(", ");
  if (typeof value === "object") {
    const entries = Object.entries(value);
    return entries.length ? entries.map(([key, item]) => `${formatField(key)}: ${formatAuditValue(item, referenceLabels)}`).join("; ") : "—";
  }
  return String(value);
}
