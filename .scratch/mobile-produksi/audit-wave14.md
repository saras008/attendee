# Audit gelombang 14 · 39 tiket mobile

| Ukuran | Hasil | Dasar penghitungan |
|---|---:|---|
| Coding | 35/38 (92,1%) | Implementasi utama tersedia di repositori |
| Pengujian otomatis langsung | 31/38 (81,6%) | Sedikitnya satu perilaku utama diuji dan lulus pada gelombang ini |
| Kesiapan produksi yang disahkan | 0/12 (0,0%) | Pilot 0/8 dan perluasan 0/4 |

Bobot tiap tiket sama. Tiket 28 hanya meminta inventaris sehingga kedua ukuran teknis memakai 38 tiket. Untuk tiket keputusan dan pengukuran, coding dinilai dari alat yang diminta. Alat siap tidak membuktikan keputusan, kapasitas atau keberhasilan lapangan. Kode parsial tidak dihitung sebagai selesai. Tes pendukung hanya memeriksa sebagian alur, alat evaluasi atau simulasi keputusan. Tes langsung dapat memakai dependensi tiruan selama perilaku utama dijalankan. Persentase tes menunjukkan cakupan tiket, bukan cakupan baris atau rasio kasus hijau.

Kesiapan dihitung terpisah dari [checklist A dan B](production-checklist.md). Bagian C dipakai berulang pada setiap tahap. [Audit lama](audit-wave13.md) memberi 0–2 poin untuk keluaran teknis dan bukti pengukuran. Angka 83,3% memakai definisi berbeda.

Lihat [hasil eksekusi dan batas](regression-wave14.md), [matriks CSV](matrix-wave14.csv) dan [status resmi](progress.md). Tautan per baris menunjukkan satu contoh bukti. Penilaian dilakukan manual. Skrip memeriksa kelengkapan, rujukan dan aritmetika tanpa menjalankan ulang tes.

| Kelompok | Coding | Tes langsung |
|---|---:|---:|
| P0 | 18/20 (90,0%) | 16/20 (80,0%) |
| P1 | 15/16 (93,8%) | 13/16 (81,2%) |
| P2 | 2/2 (100,0%) | 2/2 (100,0%) |

## Penilaian per tiket

| Tiket | Kode | Tes otomatis | Bukti dan batas |
|---|---|---|---|
| [01 Distribusi](issues/01-distribusi.md) | [tersedia](../../mobile/scripts/build_release.sh) | [langsung](../../mobile/scripts/test_release_pair.py) | [Build](regression-wave14.md) · Build dan tanda tangan APK/AAB sintetis diperiksa. Instalasi serta distribusi resmi belum diuji. |
| [02 Migrasi perangkat](issues/02-perangkat.md) | [tersedia](../../app/services/device_replacements.py) | [langsung](../../mobile/test/features/auth/device_migration_test.dart) | [Flutter](verification-02.md) · Status migrasi dan akses instalasi. Ulangi pemindahan di dua ponsel. |
| [03 Antrean luring](issues/03-luring.md) | [tersedia](../../mobile/lib/core/sync/sync_cycle.dart) | [langsung](../../mobile/test/core/sync/sync_cycle_test.dart) | [Flutter](verification-03.md) · Siklus antrean dan pemulihan koneksi. Uji proses OS terhenti dan bukti fisik. |
| [04 Pilot](issues/04-pilot.md) | [tersedia](../../app/services/pilot_rollout.py) | [pendukung](../../tests/test_pilot_rollout.py) | [Unit](verification-04.md) · Evaluator hari pilot dan rekonsiliasi. Belum ada izin 34 atau 14 hari data. |
| [05 Kegagalan absensi](issues/05-absensi.md) | [tersedia](../../mobile/lib/features/attendance/data/checkout_reminders.dart) | [langsung](../../mobile/test/features/attendance/checkout_reminder_test.dart) | [Flutter](verification-05.md) · Jadwal pengingat, pembatalan dan pemulihan GPS. Verifikasi reboot, kamera dan baterai. |
| [06 Navigasi](issues/06-navigasi.md) | [tersedia](../../mobile/lib/app/shell/app_shell.dart) | [langsung](../../mobile/test/features/home/app_shell_test.dart) | [Flutter](verification-06.md) · Navigasi dan pencabutan akses tim. Uji lapangan dengan peran nyata. |
| [07 SOS](issues/07-sos.md) | [tersedia](../../mobile/lib/features/emergency/presentation/sos_screen.dart) | [langsung](../../mobile/test/features/emergency/sos_outbox_test.dart) | [Flutter](verification-07.md) · Antrean SOS dan kunci idempotensi. Ukur waktu sampai operator pada dua klien. |
| [08 Sesi](issues/08-keamanan.md) | [tersedia](../../mobile/lib/app/session_guard.dart) | [langsung](../../mobile/test/session_guard_test.dart) | [Flutter](verification-08.md) · Kunci sesi dan perpindahan akun. Keystore, biometrik lokal dan layar fisik terbuka. |
| [09 Performa](issues/09-performa.md) | [tersedia](../../mobile/lib/features/proof/storage_usage.dart) | [langsung](../../mobile/test/proof_performance_test.dart) | [Flutter](verification-09.md) · Ruang penyimpanan dan alur foto. Profil RAM 3 GB dan baterai delapan jam belum tersedia. |
| [10 Versi](issues/10-pembaruan.md) | [tersedia](../../app/services/mobile_updates.py) | [langsung](../../mobile/test/features/home/update_banner_test.dart) | [Flutter](verification-10.md) · Tampilan kebijakan versi. Ulangi pada aplikasi lama di staging. |
| [11 Diagnostik](issues/11-diagnostik.md) | [parsial](../../mobile/lib/core/error/crash_diagnostics.dart) | [pendukung](../../mobile/test/core/error/staging_reporter_test.dart) | [Flutter](verification-11.md) · Adapter tersanitasi dengan pengirim tiruan. SDK Crashlytics dan simbol vendor menunggu privasi 29. |
| [12 Monitoring](issues/12-monitoring.md) | [tersedia](../../app/services/mobile_health.py) | [langsung](../../tests/test_mobile_health.py) | [PostGIS](verification-12.md) · Isolasi panel dan kesegaran laporan. Bandingkan dengan sumber layanan aktif. |
| [13 Laporan mobile](issues/13-bantuan.md) | [tersedia](../../mobile/lib/features/profile/presentation/support_screen.dart) | [langsung](../../mobile/test/features/profile/support_test.dart) | [Flutter](verification-13.md) · Formulir, balasan dan diagnostik opsional. Konfirmasi lintas klien. |
| [14 Kalender](issues/14-absensi-pribadi.md) | [tersedia](../../mobile/lib/features/attendance/data/personal_calendar.dart) | [langsung](../../mobile/test/features/attendance/clarifications_screen_test.dart) | [Flutter](verification-14.md) · Pengajuan koreksi. Cocokkan dua shift dan nomor bukti lintas malam. |
| [15 Aktivitas](issues/15-aktivitas.md) | [tersedia](../../mobile/lib/app/shell/work_tabs.dart) | [langsung](../../mobile/test/features/home/activity_summary_test.dart) | [Flutter](verification-15.md) · Ringkasan aktivitas dan akses sesuai peran. Verifikasi pergantian lokasi saat aktif. |
| [16 Kotak masuk](issues/16-notifikasi.md) | [tersedia](../../mobile/lib/features/guard_notifications/domain/guard_notification.dart) | [langsung](../../mobile/test/features/guard_notifications/inbox_test.dart) | [Flutter](verification-16.md) · Kotak masuk dan pembatasan tujuan. Ulangi dengan FCM nyata dan izin OS. |
| [17 Panduan](issues/17-panduan.md) | [tersedia](../../mobile/lib/features/profile/presentation/first_guide.dart) | [langsung](../../mobile/test/features/home/app_shell_test.dart) | [Flutter](verification-17.md) · Panduan awal ditunda, dilanjutkan dan dibuka ulang. Nilai kemudahan bersama pengguna baru. |
| [18 Identitas](issues/18-identitas.md) | [tersedia](../../mobile/lib/core/identity/mobile_brand.dart) | [langsung](../../mobile/test/core/identity/mobile_brand_test.dart) | [Flutter](verification-18.md) · Validasi warna dan logo. Periksa kontak setelah berganti organisasi. |
| [19 Konfigurasi](issues/19-konfigurasi.md) | [tersedia](../../app/services/mobile_config.py) | [langsung](../../tests/test_mobile_config.py) | [PostGIS](verification-19.md) · Konfigurasi efektif dan batas akses. Konfirmasi persetujuan pada staging. |
| [20 Akses](issues/20-akses.md) | [tersedia](../../app/api/v1/endpoints/device_management.py) | [langsung](../../tests/test_device_replacements.py) | [PostGIS](verification-20.md) · Pemulihan berizin dan batas atasan. Verifikasi pemberitahuan dan identitas operator. |
| [21 Insiden](issues/21-peringatan.md) | [tersedia](../../mobile/lib/core/sync/queue_report.dart) | [langsung](../../mobile/test/core/sync/queue_report_test.dart) | [Flutter](verification-21.md) · Pelaporan antrean dan cakupan pemilik. Jalankan eskalasi dengan piket nyata. |
| [22 Push](issues/22-push.md) | [tersedia](../../app/services/mobile_push.py) | [langsung](../../tests/test_mobile_push.py) | [PostGIS](verification-22.md) · Siklus token dan pengiriman lewat layanan tiruan. Penerimaan FCM fisik belum terbukti. |
| [23 Pusat bantuan](issues/23-tiket.md) | [tersedia](../../app/api/v1/endpoints/support.py) | [langsung](../../tests/test_support.py) | [PostGIS](verification-23.md) · Siklus tiket dan isolasi organisasi. Verifikasi MFA dan migrasi staging. |
| [24 Beban pilot](issues/24-beban.md) | [tersedia](../../tests/test_mobile_sync_http.py) | [langsung](../../tests/test_mobile_sync_http.py) | [HTTP](perf-wave14.md) · Lonjakan 50 pengirim dan pengulangan lintas proses. Perlu inferensi aktual dan host khusus. |
| [25 Lingkungan](issues/25-lingkungan.md) | [tersedia](../../docker-compose.mobile-staging.yml) | [langsung](../../scripts/check-mobile-staging.py) | [Startup](verification-25.md) · Validasi isolasi Compose dan pemeriksaan startup. CI serta kredensial resmi terpisah. |
| [26 Pemulihan](issues/26-pemulihan.md) | [tersedia](../../scripts/recovery_drill.py) | [langsung](../../tests/passkey_restore.py) | [Restore](deploy-wave14.md) · Pemulihan logis lokal dan pemeriksaan akses. PITR, bukti lintas host dan target RPO/RTO tetap terbuka. |
| [27 Otomasi rilis](issues/27-rilis.md) | [tersedia](../../.github/workflows/ci.yml) | [pendukung](../../tests/test_release_review.py) | [Unit](verification-27.md) · Penolakan hasil CI yang tidak lengkap. Jalankan pipeline resmi dengan persetujuan independen. |
| [28 Baseline](issues/28-audit.md) | [NA](../../.scratch/mobile-produksi/baseline-inventory.md) | — | [Inventaris](baseline.md) · Audit inventaris saja. Snapshot sebelumnya dipertahankan sebagai riwayat. |
| [29 Privasi dan wajah](issues/29-privasi.md) | [tersedia](../../app/biometrics/services/privacy.py) | [langsung](../../tests/test_face_privacy.py) | [PostGIS](verification-29.md) · Izin umum tidak mengizinkan wajah. Akurasi, keaktifan dan kalibrasi independen masih terbuka. |
| [30 Penerimaan](issues/30-penerimaan.md) | [tersedia](../../app/backups/receipts.py) | [langsung](../../tests/test_receipt_durability.py) | [PostGIS](verification-30.md) · Penolakan konfirmasi bila penyimpanan gagal. Verifikasi replika dan bukti nyata. |
| [31 Bukti inti](issues/31-inti.md) | [tersedia](../../mobile/lib/features/attendance/presentation/attendance_flow_screen.dart) | [langsung](../../mobile/test/features/attendance/attendance_flow_screen_test.dart) | [Flutter](verification-31.md) · Keputusan absensi dan bukti lokal. Ukur tiga langkah dan 15 detik di perangkat. |
| [32 Indikator](issues/32-indikator.md) | [parsial](../../app/api/v1/endpoints/pilot_window.py) | [langsung](../../tests/test_pilot_sources.py) | [Monitoring](monitor-wave14.md) · Pengiriman otomatis runner staging dan rekonsiliasi panel lulus. Pemicu setelah proses berhenti dan sumber vendor belum terintegrasi. |
| [33 Regresi dan UAT](issues/33-uat.md) | [tersedia](../../scripts/mobile_uat.py) | [pendukung](../../scripts/test_kit_browser.py) | [Chromium](verification-33.md) · Draf dan ekspor 63 tugas. Belum ada hasil manusia dari 14 peserta. |
| [34 Izin pilot](issues/34-izin-pilot.md) | [tersedia](../../scripts/pilot_readiness.py) | [pendukung](../../tests/test_pilot_readiness.py) | [Unit](verification-34.md) · Evaluasi syarat pilot. Tujuh keputusan dan bukti kandidat belum tersedia. |
| [35 Perluasan](issues/35-perluasan.md) | [tersedia](../../app/services/pilot_rollout.py) | [pendukung](../../tests/test_pilot_rollout.py) | [Unit](verification-35.md) · Pemeriksa tahapan dan penghentian. Perlu pilot 04 dan kapasitas 38 sebelum perluasan. |
| [36 Lima peran](issues/36-peran.md) | [tersedia](../../mobile/lib/app/shell/work_tabs.dart) | [langsung](../../mobile/test/features/role_workflows_test.dart) | [Flutter](verification-36.md) · Widget lima peran termasuk perubahan izin. Ulangi alur lengkap pada kandidat sama. |
| [37 Rollback](issues/37-rollback.md) | [tersedia](../../scripts/rollback_drill.py) | [langsung](../../scripts/rollback_drill.py) | [Rollback](regression-wave14.md) · Kandidat, API lama dan kandidat kembali mempertahankan enam penerimaan unik. Uji pembaruan APK tetap terbuka. |
| [38 Kapasitas](issues/38-skala.md) | [parsial](../../scripts/scale_mobile.py) | [pendukung](../../tests/test_scale_mobile.py) | [Unit](perf-wave14.md) · Peluncur sintetis tersedia sampai 10.000. HTTP dua proses baru mencakup 50 dan 1.000. Isolasi tambahan mengikuti hasil ukur. |
| [39 Tema dan iOS](issues/39-penyempurnaan.md) | [tersedia](../../mobile/lib/app/theme/app_theme.dart) | [langsung](../../mobile/test/core/identity/field_theme_test.dart) | [Flutter](verification-39.md) · Tema dan kontras. UAT malam dan keputusan kajian iOS masih terbuka. |
