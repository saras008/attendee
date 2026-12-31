# Audit awal fitur web

Seluruh berkas page.tsx dipetakan, termasuk pengalihan. Bukti ini berasal dari pembacaan sumber. Tidak ada hasil uji runtime yang disimpulkan dari keberadaan halaman atau tes. Kolom uji menunjukkan berkas uji halaman yang berdampingan bila ada.

| Rute dan kode | Koneksi yang tampak atau pemeriksaan lanjutan | Status awal | Uji halaman | Tiket |
|---|---|---|---|---|
| [/](<../../frontend/src/app/page.tsx>) | Pengalihan ke /dashboard. Periksa tujuan khusus Client Viewer setelah login | Belum diverifikasi | — | [06](issues/06-auth.md) |
| [/announcements](<../../frontend/src/app/(portal)/announcements/page.tsx>) | `announcements.list, offices.list, announcements.create` · Pengumuman memakai daftar lokasi. Periksa halaman kedua dan pengumuman wajib | Belum diverifikasi | [Uji](<../../frontend/src/app/(portal)/announcements/page.test.tsx>) | [50](issues/50-notify.md) |
| [/attendance-policies](<../../frontend/src/app/(portal)/attendance-policies/page.tsx>) | Kebijakan absensi. Periksa cakupan lokasi serta versi efektif | Belum diverifikasi | [Uji](<../../frontend/src/app/(portal)/attendance-policies/page.test.tsx>) | [29](issues/29-policy.md) |
| [/attendance-policies/editor](<../../frontend/src/app/(portal)/attendance-policies/editor/page.tsx>) | Editor kebijakan. Uji draf yang berubah sesudah disetujui | Belum diverifikasi | — | [29](issues/29-policy.md) |
| [/attendance/live](<../../frontend/src/app/(portal)/attendance/live/page.tsx>) | `dashboard.summary, attendance.records, offices.list` · Ringkasan dan catatan terpisah. Dialog mengarahkan tinjauan ke mobile | Perlu perbaikan | [Uji](<../../frontend/src/app/(portal)/attendance/live/page.test.tsx>) | [32](issues/32-review.md) |
| [/audit](<../../frontend/src/app/(portal)/audit/page.tsx>) | `audit.list` · Daftar audit berpaginasi. Periksa penyamaran nilai sensitif | Belum diverifikasi | [Uji](<../../frontend/src/app/(portal)/audit/page.test.tsx>) | [09](issues/09-logs.md) |
| [/audit-logs](<../../frontend/src/app/(portal)/audit-logs/page.tsx>) | Pengalihan ke /audit. Pastikan peran tanpa hak ditolak | Belum diverifikasi | — | [09](issues/09-logs.md) |
| [/cleaning/areas](<../../frontend/src/app/(portal)/cleaning/areas/page.tsx>) | `offices.list, cleaning.areas, cleaning.areaAssignments dan lainnya` · Area dan penugasan. Uji paket bersama dan pergantian hari | Belum diverifikasi | [Uji](<../../frontend/src/app/(portal)/cleaning/areas/page.test.tsx>) | [61](issues/61-clean.md) |
| [/client-portal](<../../frontend/src/app/(portal)/client-portal/page.tsx>) | Portal agregat. Uji batas klien dan aktivasi mandiri | Belum diverifikasi | — | [73](issues/73-portal.md) |
| [/dashboard](<../../frontend/src/app/(portal)/dashboard/page.tsx>) | `dashboard.summary` · Tiga siklus pembaruan. Waktu sukses gabungan dapat menutupi bagian terlambat | Perlu perbaikan | [Uji](<../../frontend/src/app/(portal)/dashboard/page.test.tsx>) | [47](issues/47-dash.md) |
| [/database-backups](<../../frontend/src/app/(portal)/database-backups/page.tsx>) | Cadangan database. Minta bukti pemulihan terpisah sebelum aktivasi | Belum diverifikasi | — | [103](issues/103-restore.md) |
| [/driver](<../../frontend/src/app/(portal)/driver/page.tsx>) | Direktori Driver. Pisahkan mode lama dari outsourcing | Belum diverifikasi | [Uji](<../../frontend/src/app/(portal)/driver/page.test.tsx>) | [65](issues/65-driver.md) |
| [/driver/dashboard](<../../frontend/src/app/(portal)/driver/dashboard/page.tsx>) | Pengalihan ke /driver/monitor. Pastikan hak tujuan diperiksa | Belum diverifikasi | — | [66](issues/66-duty.md) |
| [/driver/journeys](<../../frontend/src/app/(portal)/driver/journeys/page.tsx>) | Menggunakan halaman monitor. Batasi fitur perjalanan pada mode lama | Belum diverifikasi | — | [65](issues/65-driver.md) |
| [/driver/monitor](<../../frontend/src/app/(portal)/driver/monitor/page.tsx>) | Monitoring Driver. Uji kesiapan dan hari kerja lintas tengah malam | Belum diverifikasi | [Uji](<../../frontend/src/app/(portal)/driver/monitor/page.test.tsx>) | [66](issues/66-duty.md) |
| [/driver/placements](<../../frontend/src/app/(portal)/driver/placements/page.tsx>) | Memakai halaman penempatan lokasi. Periksa eksklusivitas klien | Belum diverifikasi | — | [65](issues/65-driver.md) |
| [/driver/portal](<../../frontend/src/app/(portal)/driver/portal/page.tsx>) | Portal PIC. Verifikasi hak kontrak dan larangan detail perjalanan pada outsourcing | Belum diverifikasi | — | [74](issues/74-drivergate.md) |
| [/driver/reports](<../../frontend/src/app/(portal)/driver/reports/page.tsx>) | Rekap Driver. Verifikasi periode asal dan revisi resmi | Belum diverifikasi | [Uji](<../../frontend/src/app/(portal)/driver/reports/page.test.tsx>) | [74](issues/74-drivergate.md) |
| [/driver/scheduling](<../../frontend/src/app/(portal)/driver/scheduling/page.tsx>) | Memakai halaman jadwal bersama. Periksa filter Driver | Belum diverifikasi | — | [38](issues/38-matrix.md) |
| [/driver/vehicles](<../../frontend/src/app/(portal)/driver/vehicles/page.tsx>) | Menggunakan direktori Driver. Cegah kewajiban kendaraan pada outsourcing | Belum diverifikasi | — | [65](issues/65-driver.md) |
| [/employees](<../../frontend/src/app/(portal)/employees/page.tsx>) | `organizations.list, employees.overview, employees.list dan lainnya` · Daftar dan ringkasan karyawan. Uji sensor data pribadi | Belum diverifikasi | [Uji](<../../frontend/src/app/(portal)/employees/page.test.tsx>) | [19](issues/19-people.md) |
| [/employees/[id]](<../../frontend/src/app/(portal)/employees/[id]/page.tsx>) | `employees.detail, employees.offices, employees.account dan lainnya` · Detail, lokasi dan akun. Bandingkan validasi akun tunggal dengan massal | Belum diverifikasi | [Uji](<../../frontend/src/app/(portal)/employees/[id]/page.test.tsx>) | [20](issues/20-account.md) |
| [/leave](<../../frontend/src/app/(portal)/leave/page.tsx>) | `leave.requests, leave.approve, leave.reject` · Daftar izin dan keputusan. Uji filter asal dan batas zona lokasi | Belum diverifikasi | [Uji](<../../frontend/src/app/(portal)/leave/page.test.tsx>) | [36](issues/36-leave.md) |
| [/login](<../../frontend/src/app/(auth)/login/page.tsx>) | `auth.login` · Login dan faktor kedua. Uji akun belum terdaftar dan sesi kedaluwarsa | Belum diverifikasi | — | [06](issues/06-auth.md) |
| [/offices](<../../frontend/src/app/(portal)/offices/page.tsx>) | `siteClients.list, employees.list, siteClients.create dan lainnya` · Kontrak lokasi. Periksa tanggal mulai dan kesinambungan identitas kontrak | Perlu perbaikan | [Uji](<../../frontend/src/app/(portal)/offices/page.test.tsx>) | [69](issues/69-contract.md) |
| [/offices/placements](<../../frontend/src/app/(portal)/offices/placements/page.tsx>) | Penempatan tim. Uji mutasi efektif dan riwayat | Belum diverifikasi | — | [22](issues/22-placement.md) |
| [/patrol/monitoring](<../../frontend/src/app/(portal)/patrol/monitoring/page.tsx>) | `guard.scans, guard.monitoringRounds` · Pemindaian dan putaran. Bedakan terlambat dan terlewat | Belum diverifikasi | [Uji](<../../frontend/src/app/(portal)/patrol/monitoring/page.test.tsx>) | [56](issues/56-patrol.md) |
| [/patrol/routes](<../../frontend/src/app/(portal)/patrol/routes/page.tsx>) | `guard.routes, guard.checkpoints, guard.checkpointCatalog dan lainnya` · Rute dan titik. Pastikan perubahan tidak merusak putaran aktif | Belum diverifikasi | [Uji](<../../frontend/src/app/(portal)/patrol/routes/page.test.tsx>) | [56](issues/56-patrol.md) |
| [/photo-backups](<../../frontend/src/app/(portal)/photo-backups/page.tsx>) | Cadangan internal. Periksa hak pembuat dan izin terpisah dari lampiran klien | Belum diverifikasi | — | [102](issues/102-backup.md) |
| [/reports](<../../frontend/src/app/(portal)/reports/page.tsx>) | `offices.list, organizations.list` · Mode laporan. Produktivitas Manpower masih berupa placeholder pada operasi | Perlu perbaikan | [Uji](<../../frontend/src/app/(portal)/reports/page.test.tsx>) | [67](issues/67-report.md) |
| [/schedules](<../../frontend/src/app/(portal)/schedules/page.tsx>) | `shiftMatrix.offices, shiftMatrix.matrix, shiftMatrix.cell dan lainnya` · Matriks shift. Uji draf dua tim dan publikasi berbeda | Belum diverifikasi | [Uji](<../../frontend/src/app/(portal)/schedules/page.test.tsx>) | [38](issues/38-matrix.md) |
| [/settings](<../../frontend/src/app/(portal)/settings/page.tsx>) | Tab administrasi akun. Periksa peran gabungan dan perubahan hak sendiri | Belum diverifikasi | — | [02](issues/02-scope.md) |
| [/shift-templates](<../../frontend/src/app/(portal)/shift-templates/page.tsx>) | `organizations.list, shifts.sites, shifts.list dan lainnya` · Template per lokasi. Uji referensi terkunci dan arsip | Belum diverifikasi | [Uji](<../../frontend/src/app/(portal)/shift-templates/page.test.tsx>) | [38](issues/38-matrix.md) |
| [/storage-settings](<../../frontend/src/app/(portal)/storage-settings/page.tsx>) | `admin.storageSettings, admin.storageSettingsTest` · Profil penyimpanan. Verifikasi hak pengubahan dan perlindungan kredensial | Belum diverifikasi | — | [102](issues/102-backup.md) |
| [/structure](<../../frontend/src/app/(portal)/structure/page.tsx>) | `organizations.list` · Divisi dan jabatan. Periksa pemisahan jabatan dari peran | Belum diverifikasi | [Uji](<../../frontend/src/app/(portal)/structure/page.test.tsx>) | [18](issues/18-org.md) |
| [/system-health](<../../frontend/src/app/(portal)/system-health/page.tsx>) | `dashboard.systemHealth` · Kesehatan sistem. Uji hilangnya worker saat API tetap hidup | Belum diverifikasi | — | [101](issues/101-metrics.md) |
| [/users](<../../frontend/src/app/(portal)/users/page.tsx>) | Pengalihan ke /settings. Uji akses URL langsung | Belum diverifikasi | — | [02](issues/02-scope.md) |

## Tambahan setelah inventaris awal

[Konfigurasi aplikasi seluler](<../../frontend/src/app/(portal)/mobile-config/page.tsx>) muncul sesudah 37 rute awal. Menu mengikuti izin akun. Verifikasi fungsional terpisah dari [uji navigasi](fase-2/ruang-kerja.md).

[Dukungan internal](<../../frontend/src/app/(portal)/support/page.tsx>) juga muncul setelah inventaris awal. Belum diuji dalam paket ini.

## Pemeriksaan di luar halaman

| Fitur dan bukti | Status awal | Dampak dan tiket |
|---|---|---|
| [app/billing/service.py](<../../app/billing/service.py>) | Penghambat produksi | Asumsi hari kerja Senin–Jumat tidak cukup untuk tagihan berbasis rotasi · [83](issues/83-billbase.md) |
| [app/client_portal/service.py](<../../app/client_portal/service.py>) | Perlu perbaikan | Penggantian konfigurasi dapat membuat ulang kontrak selain Driver · [69](issues/69-contract.md) |
| [app/services/employee_service.py](<../../app/services/employee_service.py>) | Penghambat produksi | Perubahan status dan akun terpisah. Buktikan pencabutan sesi end-to-end · [27](issues/27-exit.md) |
| [docs/device-binding.md](<../../docs/device-binding.md>) | Penghambat produksi | Registrasi dan penggantian perangkat dibatasi. Buktikan jalur onboarding pilot yang diizinkan · [13](issues/13-device.md) |
| [docs/PRODUCTION_HARDENING.md](<../../docs/PRODUCTION_HARDENING.md>) | Belum tersedia | Isolasi saat ini mengandalkan aplikasi. Uji setiap jalur akses sebelum RLS · [04](issues/04-rls.md) |
| [docs/PRODUCTION_HARDENING.md](<../../docs/PRODUCTION_HARDENING.md>) | Penghambat produksi | Bukti validasi biometrik belum tersedia untuk aktivasi · [14](issues/14-bio.md) |
| [scripts/load_test.py](<../../scripts/load_test.py>) | Implementasi belum lengkap | Probe baca belum membuktikan kapasitas transaksi dan unggahan · [105](issues/105-load.md) |
| [app/roster/service.py](<../../app/roster/service.py>) | Implementasi belum lengkap | Alur penggantian awal dibatasi sebelum check-in · [44](issues/44-handover.md) |
| [app/phase6/report_detail.py](<../../app/phase6/report_detail.py>) | Belum diverifikasi | Menit lembur tersedia, kalkulasi nominal belum dibuktikan · [94](issues/94-paycalc.md) |
| [docs/driver-rollout.md](<../../docs/driver-rollout.md>) | Penghambat produksi | Outsourcing dibatasi pada uji sintetis · [74](issues/74-drivergate.md) |
| [docs/multi-model-vibe-coding-context.md](<../../docs/multi-model-vibe-coding-context.md>) | Belum diverifikasi | Panduan menyebut placeholder QR kamera. Verifikasi ulang di perangkat · [64](issues/64-qr.md) |

## Pekerjaan terdahulu

Periksa ulang di versi saat ini sebelum membuat perbaikan. Tautan review pada tiket lama 02 sudah berubah menjadi petunjuk mobile di dialog web. Verifikasi hasil aktual sebelum menutup temuan.

- [Tugas Cleaning hilang setelah tengah malam](../audit-alur-814/issues/01-cleaning-malam.md) → [61 · Pantau pelaksanaan Cleaning per area](issues/61-clean.md)
- [Tautan tinjauan absensi membuka cuti](../audit-alur-814/issues/02-review-absensi.md) → [32 · Tinjau dan koreksi di web](issues/32-review.md)
- [Pengajuan sendiri dapat hilang dari daftar mobile](../audit-alur-814/issues/03-cuti-terpotong.md) → [36 · Validasi izin dan cuti lintas periode](issues/36-leave.md)
- [Mobile melewatkan absensi bertanggal besok](../audit-alur-814/issues/04-absensi-aktif.md) → [28 · Selaraskan catatan per penugasan](issues/28-attendance.md)
- [Mobile hanya memuat 100 tinjauan terbaru](../audit-alur-814/issues/05-antrean-absensi.md) → [32 · Tinjau dan koreksi di web](issues/32-review.md)
- [Pengumuman wajib dapat hilang dari kotak masuk](../audit-alur-814/issues/06-pengumuman.md) → [01 · Validasi inventaris dan tiket lama](issues/01-audit.md)
- [Pilihan lokasi pengumuman berhenti di 100](../audit-alur-814/issues/07-lokasi-pengumuman.md) → [01 · Validasi inventaris dan tiket lama](issues/01-audit.md)
- [Detail dari dashboard mengabaikan filter cuti](../audit-alur-814/issues/08-filter-cuti.md) → [47 · Tunjukkan kesegaran tiap bagian](issues/47-dash.md)
- [Batas pembatalan cuti berbeda menurut zona perangkat](../audit-alur-814/issues/09-zona-cuti.md) → [36 · Validasi izin dan cuti lintas periode](issues/36-leave.md)
- [Semua hari cuti lintas tahun dibebankan ke tahun mulai](../audit-alur-814/issues/10-kuota-tahunan.md) → [36 · Validasi izin dan cuti lintas periode](issues/36-leave.md)
- [database-backup](../database-backup/spec.md) → [103 · Simulasikan pemulihan terisolasi](issues/103-restore.md)
- [backup-foto-r2](../backup-foto-r2/spec.md) → [102 · Buktikan pencadangan menyeluruh](issues/102-backup.md)
- [watermark-foto](../watermark-foto/spec.md) → [91 · Verifikasi rekap berfoto ADR 0026](issues/91-photo.md)
- [rekap-berfoto](../rekap-berfoto/spec.md) → [91 · Verifikasi rekap berfoto ADR 0026](issues/91-photo.md)

## Aturan perubahan status

Untuk setiap rute, catat bukti UI, API, persistensi, kewenangan, isolasi, logika, validasi, responsivitas, memuat, kosong, galat, audit, uji dan bebas simulasi. Tandai setiap aspek lulus, gagal, belum diuji atau tidak berlaku dengan alasan. Gunakan status terverifikasi siap untuk lingkup rilis hanya setelah seluruh syarat relevan lulus. Status lain ialah perlu perbaikan, implementasi belum lengkap, penghambat produksi, belum tersedia atau belum diverifikasi.

## Lembar pembuktian Q203

[Uji ulang dan bukti tambahan](audit-01/verifikasi.md) memperbarui matriks awal. L hanya berlaku pada sampel yang dicatat.

[Hasil dan batas audit 31 Desember 2026](audit-01/hasil.md) · [Bukti per peran](audit-01/rute.md) · [Uji](audit-01/pengujian.md) · [Regresi lama](audit-01/regresi.md)

L berarti lulus untuk pemeriksaan terbatas di bawah, G gagal, B belum terbukti. X berlaku untuk pengalihan tanpa operasi data mandiri. Nomor bukti sama dengan baris di matriks peran. Semua baris memakai salinan kerja berbasis 0bab090.

- FE memeriksa navigasi tanpa exception. Layar mengukur luapan horizontal dokumen pada ukuran sampel. Uji berarti navigasi otomatis dijalankan. Ketiganya belum menilai seluruh kontrol.
- API mencakup pembacaan modul dengan respons 2xx setidaknya pada satu peran, di luar sesi dan pemberitahuan umum. Hak mencakup penolakan tampilan serta akses baca pada sampel. B bila hanya ada simulasi positif, respons campuran yang perlu ditelaah atau hanya pengalihan. Login diuji lewat BFF, halaman formulir hanya dibuka.
- DB, Org, Valid dan Audit menunggu pembuktian per operasi melalui baca ulang, organisasi pembanding, input tidak sah dan pemeriksaan jejak. Atur menunggu skenario bisnis lengkap. L pada aturan karyawan dan lokasi merujuk ke dua regresi P0. Bukti DB memakai baca ulang. Bukti Org dan Audit mengacu pada pengujian isolasi, profil, portal dan log.
- Muat dan Kosong memakai deteksi halaman yang dijelaskan dalam uji ulang. B berarti indikator belum teramati atau belum dapat dinilai. G berarti keadaan kosong tampil saat galat. Galat L hanya mendeteksi teks galat setelah simulasi 503. Prod menunggu verifikasi konfigurasi target dan sumber data tiap widget.

| Rute | FE | API | DB | Hak | Org | Atur | Valid | Layar | Muat | Kosong | Galat | Audit | Uji | Prod | Bukti |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| / | L | X | X | B | X | X | X | L | X | X | X | X | L | B | [1](audit-01/rute.md) |
| /announcements | L | L | B | L | B | B | B | L | L | L | L | B | L | B | [2](audit-01/rute.md) |
| /attendance-policies | L | L | B | L | B | B | B | L | L | B | L | B | L | B | [3](audit-01/rute.md) |
| /attendance-policies/editor | L | L | B | B | B | B | B | L | L | B | L | B | L | B | [4](audit-01/rute.md) |
| /attendance/live | L | L | B | B | B | B | B | L | L | L | L | B | L | B | [5](audit-01/rute.md) |
| /audit | L | L | B | L | L | B | B | L | L | B | L | L | L | B | [6](audit-01/rute.md) |
| /audit-logs | L | X | X | B | X | X | X | L | X | X | X | X | L | B | [7](audit-01/rute.md) |
| /cleaning/areas | L | L | B | L | B | B | B | L | L | L | L | B | L | B | [8](audit-01/rute.md) |
| /client-portal | L | X | X | B | X | X | X | L | X | X | X | X | L | B | [9](audit-01/rute.md) |
| /dashboard | L | L | B | L | B | B | B | L | L | B | L | B | L | B | [10](audit-01/rute.md) |
| /database-backups | L | L | B | L | B | B | B | L | L | B | L | B | L | B | [11](audit-01/rute.md) |
| /driver | L | L | B | L | L | B | B | L | L | L | L | B | L | B | [12](audit-01/rute.md) |
| /driver/dashboard | L | X | X | B | X | X | X | L | X | X | X | X | L | B | [13](audit-01/rute.md) |
| /driver/journeys | L | L | B | L | B | B | B | L | L | B | L | B | L | B | [14](audit-01/rute.md) |
| /driver/monitor | L | L | B | L | B | B | B | L | L | B | L | B | L | B | [15](audit-01/rute.md) |
| /driver/placements | L | L | B | L | B | B | B | L | L | L | L | B | L | B | [16](audit-01/rute.md) |
| /driver/portal | L | L | B | L | B | B | B | L | L | L | L | B | L | B | [17](audit-01/rute.md) |
| /driver/reports | L | L | B | L | L | B | B | L | L | L | L | B | L | B | [18](audit-01/rute.md) |
| /driver/scheduling | L | L | B | L | B | B | B | L | L | L | L | B | L | B | [19](audit-01/rute.md) |
| /driver/vehicles | L | L | B | L | B | B | B | L | L | L | L | B | L | B | [20](audit-01/rute.md) |
| /employees | L | L | B | L | L | B | B | L | L | L | L | B | L | B | [21](audit-01/rute.md) |
| /employees/[id] | L | L | L | L | L | L | L | L | L | B | L | L | L | B | [22](audit-01/rute.md) |
| /leave | L | L | B | L | B | B | B | L | L | L | L | B | L | B | [23](audit-01/rute.md) |
| /login | L | L | B | L | B | L | L | L | B | B | B | B | L | B | [24](audit-01/rute.md) |
| /offices | L | L | L | L | B | L | L | L | L | G | G | B | L | B | [25](audit-01/rute.md) |
| /offices/placements | L | L | B | L | B | B | B | L | B | G | G | B | L | B | [26](audit-01/rute.md) |
| /patrol/monitoring | L | L | B | L | B | B | B | L | L | B | L | B | L | B | [27](audit-01/rute.md) |
| /patrol/routes | L | L | B | L | B | B | B | L | L | G | G | B | L | B | [28](audit-01/rute.md) |
| /photo-backups | L | L | B | L | L | B | B | L | B | B | L | B | L | B | [29](audit-01/rute.md) |
| /reports | L | L | B | B | L | B | B | L | L | L | L | B | L | B | [30](audit-01/rute.md) |
| /schedules | L | L | B | L | B | B | B | L | L | L | L | B | L | B | [31](audit-01/rute.md) |
| /settings | L | L | B | L | B | B | B | L | L | B | L | B | L | B | [32](audit-01/rute.md) |
| /shift-templates | L | L | B | L | B | B | B | L | L | L | L | B | L | B | [33](audit-01/rute.md) |
| /storage-settings | L | L | B | L | B | B | B | L | L | B | L | B | L | B | [34](audit-01/rute.md) |
| /structure | L | L | B | L | B | B | B | L | L | L | L | B | L | B | [35](audit-01/rute.md) |
| /system-health | L | L | B | L | B | B | B | L | L | L | L | B | L | B | [36](audit-01/rute.md) |
| /users | L | X | X | B | X | X | X | L | X | X | X | X | L | B | [37](audit-01/rute.md) |
