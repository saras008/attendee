# Regresi audit 814

Gejala lama tidak muncul pada cakupan uji berikut. Bukti ini terbatas pada komponen atau API yang disebut. Belum ada putaran terpadu pada perangkat fisik. Lihat [hasil pengujian](pengujian.md).

| Tiket lama | Kasus | Bukti dan batas |
|---|---|---|
| [01](../../audit-alur-814/issues/01-cleaning-malam.md) | Cleaning malam | Flutter cleaning_screen_test.dart memasukkan aktivitas setelah tengah malam pada sif berjalan. API penugasan mencakup prefer_active. Belum diuji sepanjang sif pada perangkat. |
| [02](../../audit-alur-814/issues/02-review-absensi.md) | Tinjauan absensi | Vitest attendance/live/page.test.tsx memeriksa teks Review Absensi di mobile dan ketiadaan tautan lama ke cuti. Sudah diperbaiki pada komponen. Tidak perlu tiket ganda. |
| [03](../../audit-alur-814/issues/03-cuti-terpotong.md) | Cuti sendiri | Flutter offset_list_test.dart membaca 201 entri. API test_leave_offset_and_server_cancellation memeriksa halaman lanjutan dan pembatalan. |
| [04](../../audit-alur-814/issues/04-absensi-aktif.md) | Absensi aktif | Flutter attendance_repository_test.dart meminta active_only. API test_early_checkin_stays_active_across_midnight_until_checkout memakai catatan 23.50 dan tanggal sif besok. ID yang sama muncul pada kedua sisi tengah malam lalu hilang setelah waktu pulang disimpan. Jam dan catatan disimulasikan. |
| [05](../../audit-alur-814/issues/05-antrean-absensi.md) | Antrean tinjauan | Flutter attendance_repository_test.dart membaca halaman kedua termasuk data lama. API test_pending_approvals_reach_record_101 membaca 100 lalu 1 dari 101 baris sintetis di PostGIS tanpa duplikasi. |
| [06](../../audit-alur-814/issues/06-pengumuman.md) | Pengumuman wajib | Flutter offset_list_test.dart mencakup 201 entri. API test_older_required_announcement_remains_reachable menjangkau pengumuman lama. |
| [07](../../audit-alur-814/issues/07-lokasi-pengumuman.md) | Lokasi pengumuman | Vitest announcements/page.test.tsx memilih dan mengirim lokasi ke-101 dari halaman kedua. API test_office_pages_do_not_overlap_for_equal_status memeriksa halaman yang berbeda. |
| [08](../../audit-alur-814/issues/08-filter-cuti.md) | Filter cuti | Vitest leave/page.test.tsx memastikan permintaan dari dashboard tidak menetap pada filter status lain. |
| [09](../../audit-alur-814/issues/09-zona-cuti.md) | Zona pembatalan | Flutter leave_models_test.dart memakai tanggal organisasi saat tanggal perangkat berbeda. API memeriksa can_cancel. |
| [10](../../audit-alur-814/issues/10-kuota-tahunan.md) | Kuota tahunan | API test_cross_year_quota_checks_each_year_and_releases_on_cancel memeriksa dua tahun dan pengembalian kuota saat batal. Konfirmasi HR untuk aturan tahun kalender masih diperlukan. |
