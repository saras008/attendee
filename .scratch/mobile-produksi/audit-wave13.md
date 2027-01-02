# Audit 39 tiket · gelombang ketiga belas

**Implementasi teknis 65/78 poin (83,3%).** Ada 26 tiket dengan keluaran utama dan 13 tiket parsial. [Skala sebelumnya](audit-wave12.md) dipertahankan. Nol berarti belum ada artefak, satu berarti parsial dan dua berarti keluaran utama sudah dibuktikan. Pengukuran membutuhkan hasil representatif. Skor mencerminkan cakupan teknis, tanpa proyeksi waktu pengerjaan.

| Kelompok | Poin | Estimasi |
|---|---:|---:|
| P0 | 32/42 | 76,2% |
| P1 | 29/32 | 90,6% |
| P2 | 4/4 | 100% |

**Persetujuan produksi 0/12.** [Delapan syarat pilot dan empat syarat perluasan](production-checklist.md) belum disahkan untuk kandidat yang sama. [Status formal](progress.md) tetap 2 terverifikasi, 33 berjalan dan 4 tertahan.

## Keputusan gelombang 13

- **32** · [Jurnal terenkripsi dan penggabungan peserta](monitor-wave13.md). Tersedia pemulihan lintas sesi dengan rencana staging, pembersihan dan rekonsiliasi per peserta. Penerima lokal mengonfirmasi isi dan menolak konflik. Transfer berkas masih melalui operator. Penyimpanan kunci pada ponsel, cakupan sepanjang operasi latar, pengiriman otomatis serta sumber sesi vendor menunggu integrasi atau pengujian. Tiket **11** tetap menunggu pemeriksaan privasi **29**.
- **38** · [Kalender dan kapasitas](perf-wave13.md). Pada 1.000 akun dan 300 pengirim, eksekusi SQL turun dari 19.500 menjadi 19.200. P95 naik dari 16,3385 menjadi 30,392 detik. Kedua pengukuran berjalan di host bersama dengan penjadwal berbeda. Seluruh 300 pengiriman ulang dikenali tanpa duplikasi. Belum ada bukti percepatan. Jangan naik ke tingkat berikutnya sebelum konfigurasi standar dan infrastruktur representatif memenuhi target.
- **26 dan 34** · [Pra-deploy dan pemulihan](deploy-wave13.md). Asal HTTPS harus sesuai dengan rencana deployment. Server, 2FA nyata, pemulihan lintas host, RPO dan RTO belum disahkan.
- **33** · [Formulir luring dan paket mandiri](uat-wave13.md). Data simulasi bukan hasil 14 peserta. Jalankan pengujian resmi pada satu kandidat setelah prasyarat terpenuhi.
- **04, 09, 24, 29, 35, 36, 37** · Sisa utama berupa pengujian perangkat, kapasitas, kalibrasi, persetujuan dan bukti operasional sesuai [matriks](coding-wave11.md). Perbaikan lanjutan mengikuti hasil pengujian.

Pemeriksaan unit pada peluncur mobile lulus 115 tes. Pemeriksaan paket menggunakan 22 tes UAT, kit dan kontrak serta dua tes startup. Jalur web lulus 34 tes dan pemeriksaan Chromium luring. Hasil tiap jalur dapat beririsan.

Hitung ulang dengan `python3 .scratch/mobile-produksi/audit-wave7.py --wave13`. Baris tanpa G13 mengikuti audit sebelumnya. Penambahan alat atau simulasi belum memenuhi kriteria akhir tiket parsial.

## Hasil per tiket

| Tiket | Prioritas | Poin | Rujukan | Hasil dan kekurangan |
|---|---|---:|---|---|
| [01 Distribusi](issues/01-distribusi.md) | P0 | 2 | [Artefak](../../mobile/scripts/build_release.sh) · [Bukti](verification-01.md) · [G10](features-wave10.md) | Pasangan sintetis dibangun ulang. Kandidat staging resmi dan distribusi tetap terbuka. |
| [02 Migrasi perangkat](issues/02-perangkat.md) | P0 | 2 | [Artefak](../../tests/test_device_migration.py) · [Bukti](verification-02.md) | Sesi dan perpindahan diuji lokal. Ulangi pada dua ponsel dengan aktivasi terbatas. |
| [03 Antrean luring](issues/03-luring.md) | P0 | 2 | [Artefak](../../mobile/lib/core/sync/sync_cycle.dart) · [Bukti](verification-03.md) · [G10](verification-38.md) | Sesi bertanda tangan digunakan ulang tanpa menghilangkan konsumsi atomik. Verifikasi antrean perangkat tetap terbuka. |
| [04 Pilot](issues/04-pilot.md) | P0 | 1 | [Artefak](../../app/services/pilot_rollout.py) · [Bukti](verification-04.md) · [G8](p0-wave8.md) · [G11](coding-wave11.md) | Rekonsiliasi lintas malam tersedia. Masukan JSON dengan kunci berulang ditolak. Izin 34 lalu pilot 14 hari serta rekonsiliasi HR dan payroll. |
| [05 Kegagalan absensi](issues/05-absensi.md) | P0 | 2 | [Artefak](../../mobile/lib/features/attendance/data/checkout_reminders.dart) · [Bukti](verification-05.md) | Jalur pemulihan dan alarm tersedia. Uji sensor, reboot, hemat baterai dan shift malam. |
| [06 Navigasi](issues/06-navigasi.md) | P1 | 2 | [Artefak](../../mobile/lib/app/shell/app_shell.dart) · [Bukti](verification-06.md) | Lima tab dan pembatasan akses diuji. UAT bergantung pada 31. |
| [07 SOS](issues/07-sos.md) | P0 | 2 | [Artefak](../../mobile/lib/features/emergency/presentation/sos_screen.dart) · [Bukti](verification-07.md) | Status dan kontak lokasi tersedia. Verifikasi penerimaan oleh operator. |
| [08 Sesi](issues/08-keamanan.md) | P0 | 2 | [Artefak](../../mobile/lib/app/session_guard.dart) · [Bukti](verification-08.md) · [G10](security-wave10.md) | Rotasi token, logout dan validitas MFA diuji secara lokal. Pengujian serentak lintas node dan perangkat belum dilakukan. |
| [09 Performa](issues/09-performa.md) | P1 | 1 | [Artefak](../../mobile/lib/features/proof/storage_usage.dart) · [Bukti](verification-09.md) · [G8](p1-wave8.md) · [G11](ux-wave11.md) | Foto ditahan selama pemeriksaan penyimpanan dan saat akun berubah. Optimasi lanjutan mengikuti hasil pengukuran. RAM 3 GB, GPS, kamera, baterai dan data pada perangkat. |
| [10 Versi](issues/10-pembaruan.md) | P1 | 2 | [Artefak](../../app/services/mobile_updates.py) · [Bukti](verification-10.md) | Kebijakan server dan UI diuji. Verifikasi aplikasi lama di staging. |
| [11 Diagnostik](issues/11-diagnostik.md) | P0 | 1 | [Artefak](../../mobile/lib/core/error/crash_diagnostics.dart) · [Bukti](verification-11.md) · [G9](security-wave9.md) · [G11](coding-wave11.md) · [G12](crash-wave12.md) | Adapter staging dan pemeriksa simbol tersedia. SDK serta laporan vendor menunggu 29. |
| [12 Monitoring](issues/12-monitoring.md) | P1 | 2 | [Artefak](../../app/services/mobile_health.py) · [Bukti](verification-12.md) · [G8](p1-wave8.md) | Panel menampilkan cakupan dan kesegaran agregat sesi per organisasi. Empat tes PostGIS lulus. Sumber produksi nyata belum diaktifkan. |
| [13 Laporan mobile](issues/13-bantuan.md) | P1 | 2 | [Artefak](../../mobile/lib/features/profile/presentation/support_screen.dart) · [Bukti](verification-13.md) | Riwayat dan diagnostik diuji. Periksa respons lintas klien setelah 23. |
| [14 Kalender](issues/14-absensi-pribadi.md) | P1 | 2 | [Artefak](../../mobile/lib/features/attendance/data/personal_calendar.dart) · [Bukti](verification-14.md) | Kalender dan koreksi diuji. Cocokkan bukti dua shift dengan staging. |
| [15 Aktivitas](issues/15-aktivitas.md) | P1 | 2 | [Artefak](../../mobile/lib/app/shell/work_tabs.dart) · [Bukti](verification-15.md) | Alur per tugas tersedia. Periksa pencabutan akses lintas peran. |
| [16 Kotak masuk](issues/16-notifikasi.md) | P1 | 2 | [Artefak](../../mobile/lib/features/guard_notifications/domain/guard_notification.dart) · [Bukti](verification-16.md) | Enam kategori tersedia. Verifikasi tautan dengan FCM dan perubahan sesi. |
| [17 Panduan](issues/17-panduan.md) | P1 | 2 | [Artefak](../../mobile/lib/features/profile/presentation/first_guide.dart) · [Bukti](verification-17.md) | Panduan ulang dan kemajuan diuji. Periksa pengalaman pengguna baru setelah 06. |
| [18 Identitas](issues/18-identitas.md) | P2 | 2 | [Artefak](../../mobile/lib/core/identity/mobile_brand.dart) · [Bukti](verification-18.md) | Warna dan logo tervalidasi. Uji isolasi kontak saat ganti organisasi. |
| [19 Konfigurasi](issues/19-konfigurasi.md) | P1 | 2 | [Artefak](../../app/services/mobile_config.py) · [Bukti](verification-19.md) | Simulasi dan riwayat diuji. Pastikan izin efektif setelah 20. |
| [20 Akses](issues/20-akses.md) | P0 | 2 | [Artefak](../../tests/test_device_replacements.py) · [Bukti](verification-20.md) | Matriks izin dan penggantian diuji. Tunggu migrasi 02 dan kanal pemberitahuan nyata. |
| [21 Insiden](issues/21-peringatan.md) | P1 | 2 | [Artefak](../../mobile/lib/core/sync/queue_report.dart) · [Bukti](verification-21.md) · [G11](coding-wave11.md) | Panel dapat memakai ekspor otomatis 32. Ambang lintas kantor diperbaiki. Retry tetap memakai izin server. Sumber aktual 32 dan latihan petugas. |
| [22 Push](issues/22-push.md) | P1 | 2 | [Artefak](../../app/services/mobile_push.py) · [Bukti](verification-22.md) | Klien dan pengirim tersedia. Pengujian memakai FCM tiruan, perlu penerimaan nyata. |
| [23 Pusat bantuan](issues/23-tiket.md) | P1 | 2 | [Artefak](../../app/api/v1/endpoints/support.py) · [Bukti](verification-23.md) | Alur status diuji. Periksa migrasi, MFA dan peran admin staging. |
| [24 Beban pilot](issues/24-beban.md) | P0 | 1 | [Artefak](../../tests/test_pilot_capacity.py) · [Bukti](verification-24.md) · [G11](capacity-wave11.md) | HTTP dua proses dan Redis lulus lokal. Stabilitas berulang dengan inferensi aktual, Redis dan jaringan terukur. |
| [25 Lingkungan](issues/25-lingkungan.md) | P0 | 2 | [Artefak](../../scripts/check-mobile-staging.py) · [Bukti](verification-25.md) · [G10](features-wave10.md) | Kontrak diperiksa sebelum pembuatan paket. CI jarak jauh belum dijalankan. |
| [26 Pemulihan](issues/26-pemulihan.md) | P0 | 1 | [Artefak](../../scripts/recovery_drill.py) · [Bukti](verification-26.md) · [G9](recovery-wave9.md) · [G11](ops-wave11.md) · [G13](deploy-wave13.md) | Konfigurasi pemulihan diperiksa. Latihan lintas host dan bukti waktu tetap terbuka. |
| [27 Otomasi rilis](issues/27-rilis.md) | P1 | 2 | [Artefak](../../scripts/release_review.py) · [Bukti](verification-27.md) | Pemeriksa dan alur CI tersedia. Tunggu eksekusi main serta peninjau independen. |
| [28 Baseline](issues/28-audit.md) | P0 | 2 | [Artefak](../../.scratch/mobile-produksi/baseline-inventory.md) · [Bukti](baseline.md) | Inventaris statis selesai sesuai cakupan. Perbarui jika kode berubah. |
| [29 Privasi dan wajah](issues/29-privasi.md) | P0 | 1 | [Artefak](../../app/biometrics/services/privacy.py) · [Bukti](verification-29.md) · [G9](security-wave9.md) · [G11](coding-wave11.md) | Kontrol privasi dan pemeriksaan statistik tersedia. Perubahan ambang mengikuti kalibrasi. Kalibrasi dan validasi independen tiap kelompok. |
| [30 Penerimaan](issues/30-penerimaan.md) | P0 | 2 | [Artefak](../../app/backups/receipts.py) · [Bukti](verification-30.md) · [G10](resilience-wave10.md) | Penulisan lokal atomik dan resolusi gangguan diuji. Penyimpanan dan replika aktual belum diuji. |
| [31 Bukti inti](issues/31-inti.md) | P0 | 2 | [Artefak](../../mobile/lib/features/attendance/presentation/attendance_flow_screen.dart) · [Bukti](verification-31.md) | Bukti lokal dan server dibedakan. Ukur 15 detik dan dua shift pada RAM 3 GB. |
| [32 Indikator](issues/32-indikator.md) | P0 | 1 | [Artefak](../../app/services/pilot_metrics.py) · [Bukti](verification-32.md) · [G8](p0-wave8.md) · [G11](coding-wave11.md) · [G12](feed-wave12.md) · [G13](monitor-wave13.md) | Jurnal staging terenkripsi dan penggabungan data per peserta tersedia. Pengiriman otomatis, sumber sesi nyata dan latihan piket belum tersedia. |
| [33 Regresi dan UAT](issues/33-uat.md) | P0 | 1 | [Artefak](../../scripts/mobile_uat.py) · [Bukti](verification-33.md) · [G8](integration-wave8.md) · [G9](release-wave9.md) · [G10](features-wave10.md) · [G11](coding-wave11.md) · [G13](uat-wave13.md) | Paket mandiri dengan draf dan ekspor CSV diuji di Chromium luring. UAT resmi 14 peserta masih terbuka. |
| [34 Izin pilot](issues/34-izin-pilot.md) | P0 | 1 | [Artefak](../../scripts/pilot_readiness.py) · [Bukti](verification-34.md) · [G11](ops-wave11.md) · [G13](deploy-wave13.md) | Pemeriksa origin, bootstrap dan konfigurasi lintas layanan tersedia. Kesiapan server dan tujuh persetujuan belum disahkan. |
| [35 Perluasan](issues/35-perluasan.md) | P1 | 1 | [Artefak](../../app/services/pilot_rollout.py) · [Bukti](verification-35.md) · [G8](p1-wave8.md) · [G11](ops-wave11.md) | Pemeriksa tahap tersedia. Pilot 04, kapasitas 38 dan keputusan tiap tahap. |
| [36 Lima peran](issues/36-peran.md) | P0 | 1 | [Artefak](../../mobile/test/features/role_workflows_test.dart) · [Bukti](verification-36.md) · [G9](release-wave9.md) · [G11](ux-wave11.md) | API dan widget lima peran diuji. Supervisor mengikuti izin per rekaman. Alur lengkap pada kandidat staging yang sama. |
| [37 Rollback](issues/37-rollback.md) | P0 | 1 | [Artefak](../../scripts/rollback_drill.py) · [Bukti](verification-37.md) · [G9](recovery-wave9.md) · [G11](ops-wave11.md) | Simulasi pergantian API mencakup SOS tertunda. Cakupan kompatibilitas alur lain perlu dibuktikan. Dua APK dengan kunci sama, upgrade dan rollback dengan antrean serta rekonsiliasi payroll. |
| [38 Kapasitas](issues/38-skala.md) | P1 | 1 | [Artefak](../../scripts/scale_mobile.py) · [Bukti](verification-38.md) · [G8](verification-38.md) · [G9](verification-38.md) · [G10](verification-38.md) · [G11](capacity-wave11.md) · [G12](capacity-wave12.md) · [G13](perf-wave13.md) | Pemeriksaan batas P95, penghentian antrean dan kueri kalender diperbaiki. Bukti skala pada lingkungan representatif belum lengkap. |
| [39 Tema dan iOS](issues/39-penyempurnaan.md) | P2 | 2 | [Artefak](../../mobile/lib/app/theme/app_theme.dart) · [Bukti](verification-39.md) · [G8](p1-wave8.md) | Lima beranda dan kamera lulus uji tema, kajian iOS awal tersedia. UAT malam fisik dan keputusan iOS masih terbuka. |
