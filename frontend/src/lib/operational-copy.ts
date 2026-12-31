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

export const SERVICE_LINE_LABELS: Record<string, string> = {
  security: "Sekuriti", cleaning: "Cleaning", manpower: "Manpower", driver: "Driver",
};

export const DRIVER_LABELS: Record<string,string> = {
  working:"Bertugas",accident:"Kecelakaan",breakdown:"Kendaraan rusak",medical:"Darurat medis",threat:"Ancaman keamanan",other:"Darurat lain",
  offline:"Bukti luring",vehicle_conflict:"Bentrok kendaraan",driver_conflict:"Bentrok waktu Driver",
  order_conflict:"Order berubah",policy_changed:"Aturan berubah",vehicle_changed:"Kendaraan berubah",
  attendance_conflict:"Di luar jam bertugas",break_conflict:"Bentrok istirahat",not_started:"Belum absen",standby:"Standby",driving:"Dalam perjalanan",
  waiting:"Menunggu penumpang",break:"Istirahat",completed:"Sudah pulang",pending:"Menunggu",accepted:"Diterima",
  reassign:"Perlu dialihkan",rejected:"Ditolak",distance:"Jarak tidak wajar",duration:"Durasi berlebih",overnight:"Lintas hari",
  interrupted:"Perjalanan terhenti",odometer:"Selisih odometer"};

export const TRIP_LABELS: Record<string, string> = {
  completed: "Selesai",
  interrupted: "Terhenti",
  waiting: "Menunggu",
  driving: "Dalam perjalanan",
};

export const DRIVER_FILE_LABELS:Record<string,string> = {
  bko:"Usulan BKO",approved:"Disetujui PIC",assigned:"Ditugaskan",cancelled:"Dibatalkan",accept:"Setujui BKO",assign:"Tetapkan pengganti",cancel:"Batalkan usulan",
  superseded:"Arsip diganti",correct:"Buat koreksi resmi",verify:"Verifikasi",validate:"Kirim ke PIC",confirm:"Konfirmasi dan kunci",return:"Kembalikan",revise:"Buat revisi",
  review:"Catat pemeriksaan",close:"Sampaikan hasil dan tutup",draft:"Menunggu supervisor",hr:"Menunggu HR",
  pic:"Menunggu PIC",locked:"Terkunci",returned:"Perlu revisi",open:"Baru",reviewed:"Sudah diperiksa",closed:"Selesai",
  complaint:"Pengaduan",rating:"Evaluasi",schedule:"Perubahan jadwal",replacement:"Pergantian personel",timesheet:"Timesheet",
};
