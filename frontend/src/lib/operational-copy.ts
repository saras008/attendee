export const STATUS_LABELS: Record<string, string> = {
  active: "Aktif",
  inactive: "Tidak aktif",
  archived: "Diarsipkan",
  approved: "Disetujui",
  rejected: "Ditolak",
  rejected_attendance: "Kehadiran ditolak",
  pending: "Menunggu",
  pending_review: "Perlu review",
  pending_approval: "Menunggu persetujuan",
  captured: "Terekam",
  submitted: "Dikirim",
  present: "Hadir",
  late: "Terlambat",
  absent: "Tidak hadir",
  on_leave: "Cuti",
  open: "Terbuka",
  resolved: "Selesai",
  dismissed: "Ditutup",
  completed: "Selesai",
  processing: "Diproses",
  partial: "Parsial",
  failed: "Gagal",
  not_required: "Tidak diperlukan",
  cancelled: "Dibatalkan",
  assigned: "Terjadwal",
  checked_in: "Sudah masuk",
  checked_out: "Sudah keluar",
  missed: "Terlewat",
  replaced: "Digantikan",
  verified: "Terverifikasi",
  enrolled: "Terdaftar",
  revoked: "Dicabut",
  ready: "Siap",
  operational: "Beroperasi",
  degraded: "Terganggu",
  unavailable: "Tidak tersedia",
  unknown: "Belum diketahui",
};

export const TERM_DEFINITIONS: Record<string, string> = {
  BKO: "Bantuan kerja operasi: penugasan personel pengganti untuk mengisi kebutuhan pos atau shift.",
  roster: "Daftar penugasan personel, pos, dan waktu kerja yang telah direncanakan.",
  geofence: "Batas lokasi digital yang digunakan untuk memeriksa apakah personel berada pada area kerja.",
  sinkronisasi:
    "Proses mengirim kejadian yang tersimpan sementara di perangkat ke server.",
  SLA: "Target tingkat layanan yang disepakati pada layanan atau kontrak.",
};

export function operationalLabel(value: string | null | undefined): string {
  const normalized = (value ?? "unknown").toLowerCase();
  return STATUS_LABELS[normalized] ?? normalized.replace(/[_-]+/g, " ");
}
