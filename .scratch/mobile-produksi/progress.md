# Progres dan bukti

[Audit gelombang 18](audit-wave18.md) · [Sinkronisasi](sync-wave18.md) · [Database](db-wave18.md) · [Kapasitas](perf-wave18.md) · [Diagnostik QA](crash-wave18.md). Dua profil standar 1.000 akun gagal P95, dua profil pool lulus lokal. Coding 36/38, tes langsung 34/38, persetujuan 0/12. Rilis ditahan.

Gelombang 17 · [Kualifikasi 1.000 akun](perf-wave17.md) · [Perbaikan 34 temuan lint](lint-wave17.md) · [Regresi backend dan mobile](regression-wave17.md) · [Paket deployment dan UAT mandiri](handoff-wave17.md).

Batas P95 60 detik terlampaui dengan hasil 72,3848 detik. Uji HTTP tingkat berikut dan perluasan ditahan. Klasifikasi tiket tetap mengacu pada audit 15. Hasil simulasi dan formulir kosong tidak dihitung sebagai persetujuan.

Gelombang 16 · [Kontrol HTTP 50 akun](perf-wave16.md) · [Crashlytics QA](crash-wave16.md) · [Pemulihan antrean](fault-wave16.md) · [Deployment dan 2FA](deploy-wave16.md).

Audit terarah tanggal 2 Januari 2027 WIB. Klasifikasi gelombang 15 dipertahankan. Tiket 11 masih memerlukan integrasi native yang disetujui. Tiket 38 masih memerlukan kualifikasi beban besar. Rilis tetap ditahan. Sidik berkas gelombang 15 merujuk keadaan lama sebelum perubahan ini.

[Audit gelombang 15](audit-wave15.md) · Coding 36/38 (94,7%), tes langsung kumulatif 34/38 (89,5%), syarat produksi disahkan 0/12. Coding parsial pada 11 dan 38. Otomasi pendukung pada 04, 34, 35 dan 38. [Hasil lokal dan batas](regression-wave15.md).

[Audit gelombang 14](audit-wave14.md) · 39 tiket ditinjau. Coding 35/38 (92,1%), tes langsung 31/38 (81,6%), syarat produksi disahkan 0/12. Tiket 28 hanya inventaris. [Eksekusi dan batas](regression-wave14.md).

[Audit gelombang 13](audit-wave13.md) · 65/78 poin teknis (83,3%). [Paket UAT mandiri](uat-wave13.md). Persetujuan pilot dan perluasan masih tertahan.

[Audit gelombang 12](audit-wave12.md) · 65/78 poin teknis (83,3%). [Regresi](regression-wave12.md). Belum ada izin pilot atau perluasan.

[Audit gelombang 11](audit-wave11.md) · 65/78 poin teknis (83,3%). [Pemisahan pekerjaan dan bukti](coding-wave11.md). Belum ada izin pilot atau perluasan.

Paket keputusan Q1–81 sudah disusun. [Audit statis 28](baseline.md) selesai. Tiket 25 lolos verifikasi lokal. [Tiket 08](verification-08.md) lulus pengujian otomatis dan menunggu verifikasi perangkat. Uji perangkat fisik, persetujuan dan rilis masih menunggu. Lihat [inventaris teknis](baseline-inventory.md). Periksa [peta dependensi](dependency-map.md) sebelum memilih pekerjaan selanjutnya.

Status triage tersimpan di setiap tiket. Tabel ini melacak pelaksanaan secara terpisah. Gunakan Belum dimulai, Berjalan, Tertahan atau Terverifikasi.

| Tiket | Prioritas | Pelaksanaan | Bukti atau penghalang |
|---|---|---|---|
| [01 Siapkan distribusi Android](issues/01-distribusi.md) | P0 | Berjalan | [Bukti 01](verification-01.md) · Login dan pembaruan staging |
| [02 Uji akses perangkat selama migrasi](issues/02-perangkat.md) | P0 | Berjalan | [193 tes Flutter, 46 kasus server, APK migrasi](verification-02.md). Menunggu uji dua HP dan verifikasi fisik tiket 08. |
| [03 Uji pekerjaan saat koneksi terputus](issues/03-luring.md) | P0 | Berjalan | [Uji otomatis dan APK staging](verification-03.md). [T06–07 lulus di server lokal](verification-30.md). Uji HP dan P95 masih terbuka. |
| [04 Ukur hasil pilot lapangan](issues/04-pilot.md) | P0 | Tertahan | [Bukti 04](verification-04.md) · Menunggu izin 34 dan 14 hari pengamatan |
| [05 Tangani kegagalan GPS, wajah, jadwal dan pulang](issues/05-absensi.md) | P0 | Berjalan | [Alarm Android, APK staging dan hasil uji](verification-05.md). Verifikasi [ponsel fisik](physical-05.md) ditunda pengguna. Validasi wajah tiket 29 masih terbuka. |
| [06 Sesuaikan navigasi dan pesan pemulihan dengan tugas](issues/06-navigasi.md) | P1 | Berjalan | [Lima tab, 229 tes Flutter dan APK staging](verification-06.md). Penutupan menunggu tiket 31. |
| [07 Bedakan penerimaan SOS dan sediakan panggilan lokasi](issues/07-sos.md) | P0 | Berjalan | [Bukti 07](verification-07.md) · Uji SOS lintas perangkat dan operator |
| [08 Amankan sesi dan data perangkat](issues/08-keamanan.md) | P0 | Berjalan | [183 tes Flutter, 58 skenario server, dua APK staging](verification-08.md). Menunggu HP dan Play Integrity asli. |
| [09 Uji GPS, baterai, foto dan ruang penyimpanan](issues/09-performa.md) | P1 | Berjalan | [Bukti 09](verification-09.md) · Profil RAM, baterai, jaringan dan foto pada perangkat |
| [10 Kendalikan versi dan peluncuran bertahap](issues/10-pembaruan.md) | P1 | Berjalan | [Bukti 10](verification-10.md) · Atestasi staging, pembaruan dan pemulihan perangkat |
| [11 Periksa privasi dan integrasikan Crashlytics](issues/11-diagnostik.md) | P0 | Berjalan | [Bukti 11](verification-11.md) · Tinjauan privasi, SDK dan crash staging |
| [12 Pantau kesehatan aplikasi per organisasi](issues/12-monitoring.md) | P1 | Berjalan | [Bukti 12](verification-12.md) · [Panel agregat teruji](p1-wave8.md), verifikasi sumber nyata terbuka |
| [13 Sediakan pelaporan masalah oleh petugas](issues/13-bantuan.md) | P1 | Berjalan | [33 tes Flutter, 6 tes API dan build staging](verification-13.md). Penutupan menunggu tiket 23. |
| [14 Sederhanakan absensi, bukti dan kalender](issues/14-absensi-pribadi.md) | P1 | Berjalan | [Bukti 14](verification-14.md) · Bukti dua shift, sinkronisasi dan koreksi pada staging |
| [15 Sesuaikan aktivitas dengan penugasan](issues/15-aktivitas.md) | P1 | Berjalan | [Bukti 15](verification-15.md) · Pergantian lingkup dan UAT peran |
| [16 Satukan notifikasi dan periksa akses tujuan](issues/16-notifikasi.md) | P1 | Berjalan | [Bukti 16](verification-16.md) · Pengiriman FCM dan UAT lintas peran |
| [17 Sediakan panduan pertama dan bantuan ulang](issues/17-panduan.md) | P1 | Berjalan | [Panduan, 45 tes Flutter dan APK staging](verification-17.md). Penutupan menunggu tiket 06. |
| [18 Terapkan identitas organisasi dan kontak lokasi](issues/18-identitas.md) | P2 | Berjalan | [Bukti 18](verification-18.md) · Logo dan kontak lintas organisasi di staging |
| [19 Kelola dan simulasikan pengaturan mobile](issues/19-konfigurasi.md) | P1 | Berjalan | [API, web, migrasi dan verifikasi](verification-19.md). Penutupan menunggu tiket 20. |
| [20 Uji izin administrasi dan pemulihan perangkat](issues/20-akses.md) | P0 | Berjalan | [Matriks izin dan uji server/web](verification-20.md). Penutupan menunggu tiket 02. |
| [21 Pantau insiden dan antrean perangkat](issues/21-peringatan.md) | P1 | Berjalan | [Bukti 21](verification-21.md) · Sumber peringatan dan uji perangkat offline |
| [22 Kirim notifikasi Android melalui FCM](issues/22-push.md) | P1 | Berjalan | [Bukti 22](verification-22.md) · Validasi pengiriman staging dan perangkat |
| [23 Hubungkan laporan petugas ke pusat bantuan](issues/23-tiket.md) | P1 | Berjalan | [Pusat bantuan, akses dan verifikasi](verification-23.md). Penutupan menunggu tiket 20. |
| [24 Ukur kapasitas dan isolasi pekerjaan berat](issues/24-beban.md) | P0 | Berjalan | [Bukti 24](verification-24.md) · Inferensi nyata dan beban gabungan |
| [25 Pisahkan lingkungan aplikasi](issues/25-lingkungan.md) | P0 | Terverifikasi | [Isolasi dan build lokal](verification-25.md) |
| [26 Uji pemulihan database dan bukti](issues/26-pemulihan.md) | P0 | Berjalan | [T20 lokal](verification-26.md) lulus. RPO 0,668 detik, RTO 31,406 detik. Uji lintas host dan beban representatif masih terbuka. |
| [27 Otomatiskan pemeriksaan rilis dan uji rollback](issues/27-rilis.md) | P1 | Berjalan | [Bukti 27](verification-27.md) · Run CI main dan persetujuan independen dengan bukti staging |
| [28 Audit baseline dan cakupan implementasi](issues/28-audit.md) | P0 | Terverifikasi | [Hasil statis](baseline.md), tanpa uji runtime |
| [29 Tutup celah privasi dan validasi biometrik](issues/29-privasi.md) | P0 | Berjalan | [Kontrol privasi, evaluasi sintetis dan APK](verification-29.md). Menunggu ambang, validasi lapangan dan persetujuan pemilik risiko. |
| [30 Lindungi transaksi terkonfirmasi saat pemulihan](issues/30-penerimaan.md) | P0 | Berjalan | [Regresi dan restore terenkripsi lulus lokal](verification-30.md). Menunggu verifikasi infrastruktur dan prasyarat 02 serta 29. |
| [31 Verifikasi jadwal, absensi dan bukti inti](issues/31-inti.md) | P0 | Berjalan | [Bukti 31](verification-31.md) · Durasi dan dua shift pada perangkat |
| [32 Ukur indikator pilot dan latih eskalasi](issues/32-indikator.md) | P0 | Berjalan | [Bukti 32](verification-32.md) · Sumber pilot dan latihan piket |
| [33 Jalankan regresi kritis dan UAT staging](issues/33-uat.md) | P0 | Berjalan | [Bukti 33](verification-33.md) · Verifikasi fisik dan UAT 14 peserta |
| [34 Putuskan kesiapan memulai pilot](issues/34-izin-pilot.md) | P0 | Tertahan | [Bukti 34](verification-34.md) · Bukti build, UAT dan persetujuan belum lengkap |
| [35 Putuskan perluasan produksi bertahap](issues/35-perluasan.md) | P1 | Tertahan | [Bukti 35](verification-35.md) · Menunggu hasil 04 dan kapasitas 38 |
| [36 Verifikasi tugas inti lima peran](issues/36-peran.md) | P0 | Berjalan | [Bukti 36](verification-36.md) · UAT lima peran pada staging |
| [37 Latih rilis dan rollback lintas versi](issues/37-rollback.md) | P0 | Berjalan | [Bukti 37](verification-37.md) · Build didukung dan API rollback aman |
| [38 Ukur kapasitas perluasan dan isolasi worker](issues/38-skala.md) | P1 | Tertahan | [Bukti 38](verification-38.md) · P95 standar 76,16–77,38 detik, pool API 16,79–18,25 detik pada 1.000 akun dan 300 transaksi |
| [39 Sempurnakan tema dan evaluasi iOS](issues/39-penyempurnaan.md) | P2 | Berjalan | [Bukti 39](verification-39.md) · Tema adaptif diuji otomatis, UAT malam dan keputusan iOS terbuka |

## Catatan awal sebelum audit 28

| Tiket | Temuan awal | Bukti yang perlu dikumpulkan |
|---|---|---|
| 01–02 | Script APK dan pembatas registrasi produksi | Matriks build, akun lama dan migrasi, penggantian perangkat |
| 03 | Hasil worker mengikuti antrean Driver | Uji kegagalan satu antrean dan keberhasilan lainnya |
| 29 | Retensi data dan validasi biometrik belum terbukti | Persetujuan dan laporan siklus data |
| 26, 30 | Target pemulihan dan ketahanan bukti berbeda | Rekonsiliasi pada titik pemulihan lebih lama |

## Format catatan pelaksanaan

Tambahkan baris per percobaan. Pertahankan riwayat kegagalan dan kaitkan hasil ulang dengan tiket.

| Waktu dan zona | Tiket, skenario | Revisi, build, lingkungan | Harapan | Hasil dan sampel | Artefak tersanitasi | Pemeriksa dan keputusan |
|---|---|---|---|---|---|---|
| 2026-12-31 11:59 UTC | 28, audit statis | Induk 0bab090 + mobile 26d28ea dengan perubahan lokal | 39 tiket dan Q1–81 | Cakupan lengkap, 91 revisi skema, 44 berkas tes Flutter | [Inventaris](baseline-inventory.md) | Codex, tahan pilot |
| 2026-12-31 12:16 UTC | 25, lingkungan | 1.0.0+10 debug, staging lokal | Isolasi dan reproduksi | 3 APK, 176 tes Flutter, 19 tes backend, 5 penolakan Gradle, ZIP identik di path yang sama | [Hasil](verification-25.md) | Codex, lolos lokal |

## Hasil audit statis per tiket

Revisi semua baris mengikuti [snapshot dan batas pemeriksaan](baseline.md). Status pelaksanaan di atas terpisah dari kondisi awal kode di bawah. Tersedia berarti lingkup tiket ditemukan lengkap secara statis. Sebagian berarti komponen relevan ada dengan persyaratan yang masih terbuka. Belum ada berarti fitur utama tidak ditemukan pada sumber yang ditinjau. Belum terbukti berarti keputusan memerlukan bukti eksekusi atau operasional. Referensi tes mencakup kontrol terkait dan tidak menyatakan seluruh kriteria diuji.

**1 tersedia (audit 28), 24 sebagian, 8 belum ada, 6 belum terbukti.** Angka ini menghitung tiket dengan lingkup gabungan. Jangan gunakan sebagai persentase fitur yang berfungsi.

| Tiket dan keputusan | Baseline | Kondisi serta lokasi bukti | Tes atau kontrol terkait | Verifikasi berikutnya |
|---|---|---|---|---|
| [01](issues/01-distribusi.md) · Q3, Q29 | Sebagian | APK ARM64 bertanda tangan dikonfigurasi, AAB dan penerusan dua flag perangkat belum ada. Revisi distribusi belum konsisten. [build_release.sh](../../mobile/scripts/build_release.sh), [build.gradle.kts](../../mobile/android/app/build.gradle.kts) | [app_config_test.dart](../../mobile/test/config/app_config_test.dart) | T16, bangun AAB dan APK dari checkout bersih, periksa login bertanda tangan. |
| [02](issues/02-perangkat.md) · Q5, Q19, Q54 | Sebagian | Login bertanda tangan dan pemulihan ada. Pendaftaran dan penggantian ditolak di prod/production meski opsi diaktifkan. [device_proofs.py](../../app/services/device_proofs.py), [device_replacements.py](../../app/services/device_replacements.py), [auth_remote_data_source.dart](../../mobile/lib/features/auth/data/auth_remote_data_source.dart) | [test_device_proofs.py](../../tests/test_device_proofs.py), [test_device_replacements.py](../../tests/test_device_replacements.py), [device_proofs_test.dart](../../mobile/test/features/auth/device_proofs_test.dart) | T01–03 dan T15, matriks akun lama/migrasi dengan konfigurasi setara produksi terisolasi. |
| [03](issues/03-luring.md) · Q4, Q12, Q13, Q14, Q25, Q26, Q47 | Sebagian | Antrean terenkripsi dan retry tersedia. Awal luring, prioritas, trigger jaringan dan hasil lintas antrean belum sesuai. [background_sync.dart](../../mobile/lib/core/sync/background_sync.dart), [operation_sync_service.dart](../../mobile/lib/core/sync/operation_sync_service.dart), [attendance_repository_impl.dart](../../mobile/lib/features/attendance/data/attendance_repository_impl.dart) | [background_refresh_test.dart](../../mobile/test/core/sync/background_refresh_test.dart), [attendance_repository_test.dart](../../mobile/test/features/attendance/attendance_repository_test.dart) | T04–07, T13–15, T17, suntik gagal sementara pada foto sebelum SOS dan uji reboot. |
| [04](issues/04-pilot.md) · Q6, Q18, Q75, Q76, Q77 | Belum terbukti | Ada rencana 14 hari tanpa hasil lapangan terverifikasi. [pilot-plan.md](../../.scratch/mobile-produksi/pilot-plan.md) | Belum ada hasil uji khusus | Ukur Q18 per build dan lokasi setelah 34, termasuk malam dan bantuan manual. |
| [05](issues/05-absensi.md) · Q8, Q9, Q10, Q11, Q13, Q77 | Sebagian | Ada retry lokasi dan alasan tanpa jadwal. Jeda 3/60 serta rangkaian pengingat pulang tidak ditemukan lengkap. [attendance_controller.dart](../../mobile/lib/features/attendance/presentation/controllers/attendance_controller.dart), [attendance_flow_screen.dart](../../mobile/lib/features/attendance/presentation/attendance_flow_screen.dart), [geofence.py](../../app/attendance/services/geofence.py) | [test_policy_runtime.py](../../tests/test_policy_runtime.py), [attendance_flow_screen_test.dart](../../mobile/test/features/attendance/attendance_flow_screen_test.dart) | T08–11, T14, cek 30 detik dan pengingat −15/+15/+60. |
| [06](issues/06-navigasi.md) · Q1, Q15, Q16, Q33, Q34, Q35, Q36 | Sebagian | Shell berbeda menurut layanan dan tema dipaksa terang. Navigasi lima tujuan belum konsisten. [app_shell.dart](../../mobile/lib/app/shell/app_shell.dart), [app.dart](../../mobile/lib/app/app.dart) | [app_shell_test.dart](../../mobile/test/features/home/app_shell_test.dart), [dashboard_screen_test.dart](../../mobile/test/features/home/dashboard_screen_test.dart) | R1–5, uji pilihan tab, teks besar, pindah peran dan tautan ditolak. |
| [07](issues/07-sos.md) · Q17, Q56 | Sebagian | Outbox dan status ada. Pesan sukses mengklaim tim diberitahu, prioritas dan nomor telepon darurat lokasi belum ditemukan. Driver secara eksplisit tidak mengirim ulang otomatis. [sos_screen.dart](../../mobile/lib/features/emergency/presentation/sos_screen.dart), [sos_outbox.dart](../../mobile/lib/features/emergency/data/sos_outbox.dart), [driver_alerts.dart](../../mobile/lib/features/driver/presentation/driver_alerts.dart) | [sos_outbox_test.dart](../../mobile/test/features/emergency/sos_outbox_test.dart), [sos_repository_test.dart](../../mobile/test/features/emergency/sos_repository_test.dart) | T19 dengan antrian foto macet, verifikasi waktu tampil operator dan panggilan simulasi. Ulangi khusus Driver setelah aplikasi ditutup. |
| [08](issues/08-keamanan.md) · Q19, Q20, Q21 | Sebagian | Keystore, pemeriksaan APK dan autentikasi lokal arsip ada. Kunci aplikasi 15 menit, proteksi layar dan Play Integrity belum ditemukan lengkap. [device_identity.dart](../../mobile/lib/core/device/device_identity.dart), [gallery.dart](../../mobile/lib/features/proof/gallery.dart), [apk_security.py](../../app/services/apk_security.py) | [test_apk_security.py](../../tests/test_apk_security.py), [test_device_sessions.py](../../tests/test_device_sessions.py), [api_client_refresh_test.dart](../../mobile/test/core/network/api_client_refresh_test.dart) | T13, T15–18, uji sebelum/sesudah 15 menit dan pratinjau aplikasi. |
| [09](issues/09-performa.md) · Q22, Q23, Q24, Q27, Q69 | Sebagian | Kompresi dan pemeriksaan ruang ada. Peringatan panel saat kurang dari 100 MiB berbeda dari Q27. Belum ada hasil ukur Q23 di audit ini. [panel.dart](../../mobile/lib/features/proof/panel.dart), [image_compressor.dart](../../mobile/lib/core/media/image_compressor.dart), [profile_performance.sh](../../mobile/scripts/profile_performance.sh) | [image_compressor_test.dart](../../mobile/test/core/media/image_compressor_test.dart), [proof_test.dart](../../mobile/test/proof_test.dart) | T12, uji batas 500/150 MB, ukur GPS, baterai dan kamera pada RAM 3 GB. |
| [10](issues/10-pembaruan.md) · Q28, Q29 | Sebagian | Versi di bawah minimum menjadi sinyal risiko APK. Belum ada alur pembaruan empat tingkat atau pengaturan kohor di klien. [apk_security.py](../../app/services/apk_security.py), [config.py](../../app/core/config.py), [app_config.dart](../../mobile/lib/config/app_config.dart) | [test_apk_security.py](../../tests/test_apk_security.py) | T16, cek batas versi, pembaruan wajib, pemulihan antrean dan penghentian kohor. |
| [11](issues/11-diagnostik.md) · Q30 | Belum ada | Crashlytics belum ditemukan pada dependensi atau inisialisasi. ADR hanya menentukan desain. [pubspec.yaml](../../mobile/pubspec.yaml), [main.dart](../../mobile/lib/main.dart), [0037-diagnostik-mobile.md](../../docs/adr/0037-diagnostik-mobile.md) | Belum ada hasil uji khusus | Setelah persetujuan privasi, uji crash staging dan tinjau data otomatis. |
| [12](issues/12-monitoring.md) · Q31, Q56, Q58 | Sebagian | Informasi versi perangkat dan SOS tersedia terpisah. Belum ditemukan panel terpadu metrik Q31. [device-management.tsx](../../frontend/src/components/settings/device-management.tsx), [command-center.tsx](../../frontend/src/components/dashboard/command-center.tsx) | [test_dashboard_summary_round1.py](../../tests/test_dashboard_summary_round1.py) | Uji dua organisasi, keterlambatan laporan dan penyegaran per sumber. |
| [13](issues/13-bantuan.md) · Q32 | Belum ada | Laporkan Masalah yang ditemukan untuk temuan kebersihan. Formulir bantuan aplikasi beserta nomor tiket tidak ditemukan. [profile_screen.dart](../../mobile/lib/features/profile/presentation/profile_screen.dart), [cleaning_issue_screen.dart](../../mobile/lib/features/cleaning/presentation/cleaning_issue_screen.dart) | Belum ada hasil uji khusus | Uji pengiriman ganda, diagnostik opsional dan riwayat pemilik. |
| [14](issues/14-absensi-pribadi.md) · Q37, Q38, Q39 | Sebagian | Riwayat dan Bukti Saya ada. Kalender per penugasan dengan koreksi dari setiap entri belum terbukti lengkap. [attendance_history_screen.dart](../../mobile/lib/features/attendance/presentation/attendance_history_screen.dart), [gallery.dart](../../mobile/lib/features/proof/gallery.dart) | [attendance_history_screen_test.dart](../../mobile/test/features/attendance/attendance_history_screen_test.dart), [proof_test.dart](../../mobile/test/proof_test.dart) | T08–09, cek dua shift, bukti, koreksi dan status peninjauan. |
| [15](issues/15-aktivitas.md) · Q40, Q41, Q42, Q43, Q44 | Sebagian | Modul per layanan dan tampilan tim tersedia. Penyatuan pengalaman lima peran belum selesai. [driver_dashboard.dart](../../mobile/lib/features/driver/presentation/driver_dashboard.dart), [cleaning_team_screen.dart](../../mobile/lib/features/cleaning/presentation/cleaning_team_screen.dart), [team_status_screen.dart](../../mobile/lib/features/patrol/presentation/team_status_screen.dart) | [driver_dashboard_test.dart](../../mobile/test/features/driver/driver_dashboard_test.dart), [cleaning_screen_test.dart](../../mobile/test/features/cleaning/cleaning_screen_test.dart), [dashboard_screen_test.dart](../../mobile/test/features/home/dashboard_screen_test.dart) | R1–5, perubahan lokasi, akses tim dan perjalanan aktif. |
| [16](issues/16-notifikasi.md) · Q45 | Sebagian | Kotak komando dan pengumuman sudah ada, belum satu pusat enam kategori dengan preferensi. [guard_notification_inbox_screen.dart](../../mobile/lib/features/guard_notifications/presentation/guard_notification_inbox_screen.dart), [dashboard_screen.dart](../../mobile/lib/features/home/presentation/dashboard_screen.dart) | [test_guard_notifications.py](../../tests/test_guard_notifications.py), [guard_notification_test.dart](../../mobile/test/features/guard_notifications/guard_notification_test.dart) | Uji tautan setelah izin dicabut, duplikat dan pesan terlambat. |
| [17](issues/17-panduan.md) · Q46 | Belum ada | Tidak ditemukan panduan awal empat tahap yang dapat diulang dari bantuan. [app_router.dart](../../mobile/lib/app/router/app_router.dart), [profile_screen.dart](../../mobile/lib/features/profile/presentation/profile_screen.dart) | Belum ada hasil uji khusus | Instal baru, tolak izin lalu pulihkan dan buka ulang panduan. |
| [18](issues/18-identitas.md) · Q48 | Sebagian | Tema dan pengaturan foto tersedia. Identitas aplikasi dinamis dan kontak per lokasi belum ditemukan menyeluruh. [app_theme.dart](../../mobile/lib/app/theme/app_theme.dart), [photo-policy.tsx](../../frontend/src/components/settings/photo-policy.tsx), [AndroidManifest.xml](../../mobile/android/app/src/main/AndroidManifest.xml) | [test_photo_proofs.py](../../tests/test_photo_proofs.py) | Ganti organisasi, uji kontras, logo rusak dan cache kontak. |
| [19](issues/19-konfigurasi.md) · Q49, Q50, Q51, Q52 | Sebagian | Flag Redis global tersedia. Sumber nilai, simulasi dan rollback konfigurasi mobile lintas tingkat belum ditemukan. [feature_flags.py](../../app/core/feature_flags.py), [config.py](../../app/api/v1/config.py), [feature_flags.dart](../../mobile/lib/core/config/feature_flags.dart) | [test_api_contract.py](../../tests/test_api_contract.py), [test_policy_versions.py](../../tests/test_policy_versions.py) | Uji konflik revisi, dua organisasi serta pewarisan tanpa melonggarkan ADR 0014. |
| [20](issues/20-akses.md) · Q53, Q54, Q55 | Sebagian | Aksi suspend/revoke, step-up dan direktori ada. Matriks lengkap Q55 perlu uji terpisah dari kebijakan reporting. [device_management.py](../../app/api/v1/endpoints/device_management.py), [rls.py](../../app/security/rls.py), [device-management.tsx](../../frontend/src/components/settings/device-management.tsx) | [test_device_replacements.py](../../tests/test_device_replacements.py), [test_rls.py](../../tests/test_rls.py), [test_tenant_isolation.py](../../tests/test_tenant_isolation.py) | T03, T18 dan R6 untuk semua lingkup peran termasuk beberapa grant. |
| [21](issues/21-peringatan.md) · Q57, Q58, Q75 | Belum ada | Alert risiko APK dan usia backup tersedia, mesin ambang teknis Q57 dan permintaan retry perangkat Q58 tidak ditemukan. [device_management.py](../../app/api/v1/endpoints/device_management.py), [monitor_backup_age.sh](../../scripts/monitor_backup_age.sh) | Belum ada hasil uji khusus | Bandingkan 1/20 dan 2/20, uji deduplikasi dan perangkat putus. |
| [22](issues/22-push.md) · Q59 | Belum ada | Ada pengiriman push kebijakan lewat URL. Integrasi token FCM Android dan pencabutan lintas sesi belum ditemukan. [policy_notices.py](../../app/attendance/services/policy_notices.py), [pubspec.yaml](../../mobile/pubspec.yaml), [0038-notifikasi-android.md](../../docs/adr/0038-notifikasi-android.md) | Belum ada hasil uji khusus | Uji rotasi token, logout, FCM mati dan jalur SOS independen. |
| [23](issues/23-tiket.md) · Q60 | Belum ada | Tidak ditemukan layanan tiket bantuan enam status di router dan dashboard. Temuan cleaning terpisah. [router.py](../../app/api/v1/router.py), [(portal)](../../frontend/src/app/(portal)), [api.py](../../app/cleaning/api.py) | Belum ada hasil uji khusus | Uji enam transisi, akses organisasi lain, buka kembali dan audit. |
| [24](issues/24-beban.md) · Q61, Q62 | Sebagian | Probe login dan GET tersedia, belum mensimulasikan beban unggah, wajah dan replay Q61. [load_test.py](../../scripts/load_test.py), [inference.py](../../app/biometrics/workers/inference.py) | [test_biometric_verification_api.py](../../tests/test_biometric_verification_api.py) | Uji 50 transaksi dalam 10 menit dengan data sintetis, cocokkan semua ID. |
| [25](issues/25-lingkungan.md) · Q63 | Sebagian | Tiga lingkungan dikenali. Satu applicationId, belum terlihat pemisahan ID staging. Isolasi layanan aktual tidak diperiksa. [app_config.dart](../../mobile/lib/config/app_config.dart), [build.gradle.kts](../../mobile/android/app/build.gradle.kts), [docker-compose.prod.yml](../../docker-compose.prod.yml) | [app_config_test.dart](../../mobile/test/config/app_config_test.dart) | Bandingkan identitas artefak dan konfigurasi tersanitasi tanpa koneksi produksi. |
| [26](issues/26-pemulihan.md) · Q64, Q74 | Sebagian | Ada pemulihan dan rekonsiliasi izin. RPO, RTO serta pemulihan semua bukti belum dibuktikan. [reconcile.py](../../app/backups/reconcile.py), [backup_database.sh](../../scripts/backup_database.sh), [backup_evidence.sh](../../scripts/backup_evidence.sh) | [test_database_backups.py](../../tests/test_database_backups.py), [test_photo_backups.py](../../tests/test_photo_backups.py) | T20 pada salinan terpisah, catat durasi dan bukti pascapemulihan. |
| [27](issues/27-rilis.md) · Q65, Q71, Q80 | Sebagian | CI memeriksa migrasi, backend, web, Flutter dan dependensi. Belum ditemukan promosi staging hingga produksi dengan rollback tervalidasi. [ci.yml](../../.github/workflows/ci.yml), [PRODUCTION_DEPLOYMENT.md](../../docs/PRODUCTION_DEPLOYMENT.md) | [ci.yml](../../.github/workflows/ci.yml) | Uji penghentian promosi, checkout bersih mobile dan kompatibilitas build lama. |
| [28](issues/28-audit.md) · Q7, Q67, Q68, Q79, Q80, Q81 | Tersedia | Inventaris statis dan pemetaan Q1–81 tersedia di paket ini. [baseline.md](../../.scratch/mobile-produksi/baseline.md), [baseline-inventory.md](../../.scratch/mobile-produksi/baseline-inventory.md) | [baseline-inventory.md](../../.scratch/mobile-produksi/baseline-inventory.md) | Periksa tautan, revisi, kelengkapan tiket, pemetaan Q dan konsistensi rantai migrasi. |
| [29](issues/29-privasi.md) · Q9, Q21, Q73 | Sebagian | Job retensi ada. Pembersihan template dilewati jika biometrik mati. Persetujuan, penahanan sah dan laporan keakuratan belum terbukti. [run_cleanup.py](../../app/jobs/run_cleanup.py), [prune_biometric_templates.py](../../app/jobs/prune_biometric_templates.py), [PRODUCTION_HARDENING.md](../../docs/PRODUCTION_HARDENING.md) | [test_retention_jobs.py](../../tests/test_retention_jobs.py), [test_biometric_verification_api.py](../../tests/test_biometric_verification_api.py) | T11, uji siklus hidup saat flag berubah dan validasi biometrik terpisah yang disahkan. |
| [30](issues/30-penerimaan.md) · Q12, Q74 | Sebagian | Deteksi duplikat dan rekonsiliasi grant ada. Belum ditemukan jaminan penerimaan berbasis sumber pemulihan independen untuk setiap transaksi. [sync_service.py](../../app/attendance/services/sync_service.py), [reconcile.py](../../app/backups/reconcile.py), [0039-penerimaan-bukti-mobile.md](../../docs/adr/0039-penerimaan-bukti-mobile.md) | [test_photo_proofs.py](../../tests/test_photo_proofs.py), [test_database_backups.py](../../tests/test_database_backups.py) | T06–07, T20, ulangi ID sama dengan isi berbeda setelah restore. |
| [31](issues/31-inti.md) · Q1, Q34, Q37, Q38, Q69 | Sebagian | Jadwal dan alur absen ada. Target tiga langkah dalam 15 detik dan dua shift pada perangkat belum terukur. [team_schedule_screen.dart](../../mobile/lib/features/team_schedule/presentation/team_schedule_screen.dart), [attendance_flow_screen.dart](../../mobile/lib/features/attendance/presentation/attendance_flow_screen.dart) | [attendance_flow_screen_test.dart](../../mobile/test/features/attendance/attendance_flow_screen_test.dart), [test_shift_matrix_api.py](../../tests/test_shift_matrix_api.py) | T08–12 pada RAM 3 GB, catat durasi dan status bukti. |
| [32](issues/32-indikator.md) · Q18, Q31, Q56, Q57, Q75 | Belum ada | Belum ditemukan pengukuran Q18 terpadu dengan korelasi ID dan prosedur piket yang diuji. [monitor_backup_age.sh](../../scripts/monitor_backup_age.sh), [command-center.tsx](../../frontend/src/components/dashboard/command-center.tsx) | Belum ada hasil uji khusus | Uji nol sampel, retry, penolakan bisnis dan latihan SEV-1. |
| [33](issues/33-uat.md) · Q69, Q70, Q71, Q72 | Belum terbukti | Skenario dan tes unit tersedia. Tidak ditemukan laporan UAT kandidat yang sama. [test-matrix.md](../../.scratch/mobile-produksi/test-matrix.md), [test](../../mobile/test) | [widget_test.dart](../../mobile/test/widget_test.dart) | T01–20 dan R1–6, 14 peserta dan ≥95% tugas rutin mandiri. |
| [34](issues/34-izin-pilot.md) · Q66, Q73, Q75, Q77, Q78 | Belum terbukti | Checklist pra-pilot tersedia. Bukti persetujuan untuk build dan lokasi tertentu belum diverifikasi. [production-checklist.md](../../.scratch/mobile-produksi/production-checklist.md), [PRODUCTION_DEPLOYMENT.md](../../docs/PRODUCTION_DEPLOYMENT.md) | Belum ada hasil uji khusus | Tahan bila satu bukti hilang, uji jalur darurat dan syarat aktivasi terbatas. |
| [35](issues/35-perluasan.md) · Q18, Q29, Q75, Q78 | Belum terbukti | Belum ada keputusan perluasan yang dibuktikan oleh hasil pilot dan tujuh persetujuan dalam paket. [production-checklist.md](../../.scratch/mobile-produksi/production-checklist.md) | Belum ada hasil uji khusus | Tinjau Q18, SEV-1/2 dan simulasi penghentian tiap tahap. |
| [36](issues/36-peran.md) · Q1, Q40, Q41, Q42, Q43, Q44 | Sebagian | Alur inti tersedia lintas modul, hasil lintas peran dan penugasan belum terverifikasi utuh. [roster_repository.dart](../../mobile/lib/features/roster/data/roster_repository.dart), [leave_screen.dart](../../mobile/lib/features/leave/presentation/leave_screen.dart), [visitors](../../mobile/lib/features/visitors) | [test_roster_api.py](../../tests/test_roster_api.py), [test_driver_mobile.py](../../tests/test_driver_mobile.py), [visitor_log_screen_test.dart](../../mobile/test/features/visitors/visitor_log_screen_test.dart) | R1–5 termasuk handover, ganti petugas dan bukti tertunda. |
| [37](issues/37-rollback.md) · Q65, Q71 | Belum terbukti | Belum ditemukan bukti latihan rollback API dengan antrean dua versi Android pada kandidat staging. [ci.yml](../../.github/workflows/ci.yml), [PRODUCTION_DEPLOYMENT.md](../../docs/PRODUCTION_DEPLOYMENT.md) | Belum ada hasil uji khusus | T16 dan T20, uji versi sebelum dan sesudah rollback. |
| [38](issues/38-skala.md) · Q61, Q62 | Belum terbukti | Belum ada hasil terverifikasi untuk tiga tingkat setelah pilot dari sumber yang ditinjau. [load_test.py](../../scripts/load_test.py), [inference.py](../../app/biometrics/workers/inference.py) | Belum ada hasil uji khusus | Uji 300/1.500/3.000 transaksi per 10 menit bertahap dan hitung kapasitas aman. |
| [39](issues/39-penyempurnaan.md) · Q2, Q33, Q48, Q68 | Belum ada | ThemeMode.light aktif. Mode gelap lanjutan dan kajian iOS belum ditemukan dalam cakupan ini. [app.dart](../../mobile/lib/app/app.dart), [app_theme.dart](../../mobile/lib/app/theme/app_theme.dart) | Belum ada hasil uji khusus | Uji malam dan aksesibilitas, nilai kelayakan iOS setelah stabilisasi. |

Pengguna menangani [verifikasi fisik](physical-checklist.md). Seluruh hasil perangkat masih menunggu pencatatan.

## Pengujian gabungan 01, 07, 31 dan 32

Pada 31 Desember 2026, `flutter test --no-pub --concurrency=2 --reporter expanded` di mobile lulus 240/240 termasuk pengujian 07 dan 31. Analisis Flutter seluruh proyek masih melaporkan satu peringatan parameter enabled pada cleaning_menu_screen dan empat saran gaya pada direct_image_uploader, camera_evidence_source, cleaning_evidence_photo dan cleaning_team_screen. Tidak ada temuan baru pada berkas absensi atau SOS. Pengujian web 15/15 dan API terisolasi 2/2 untuk [07](verification-07.md), indikator sintetis 11/11 untuk [32](verification-32.md). Hasil ini belum mengizinkan perluasan pilot.

## Gelombang kedua · 11, 24, 36 dan 37

31 Desember 2026 · Flutter gabungan lulus 254/254 melalui `flutter test --no-pub --concurrency=3 -r expanded`. Tes terfokus tiket 11, 36 dan antrean 37 termasuk dalam hitungan ini. Tiga regresi API SOS lulus pada PostGIS sekali pakai. Simulasi 24 mencatat P95 26,12 detik untuk 50 transaksi. Kandidat dapat membaca ulang SOS dari API pembanding, tetapi API pembanding belum aman untuk pemulihan produksi. Semua tiket gelombang ini tetap berjalan.

## Gelombang ketiga · 10, 14, 15 dan 33

31 Desember 2026 · Flutter 269/269 dan analisis bersih, web 17/17, backend 33/33, integrasi 22/22. Migrasi sampai 0108 dan latihan rollback lokal lulus. Hasil per tahap dapat tumpang tindih. Lihat [regresi](verification-33.md) dan [protokol UAT](uat-33.md). Jangan mengaktifkan pembaruan wajib sampai kompatibilitas Play dan pemulihan antrean teruji. Ringkasan supervisor lintas layanan belum lengkap. Pengujian manusia belum dimulai.

## Gelombang keempat · 09, 12, 22 dan 27

31 Desember 2026 · Flutter 279/279 dan analisis bersih. Varian Android debug staging dengan dan tanpa SDK FCM berhasil dikompilasi memakai konfigurasi sintetis. Uji API terisolasi monitoring 1/1 dan push 2/2. Enam uji pemeriksa rilis lulus. Migrasi sampai 0110 dan rollback API tiga tahap berhasil dengan enam tanda terima unik. Belum ada pengiriman nyata, keputusan promosi, persetujuan UAT atau publikasi. Lihat [lembar fisik](physical-checklist.md) dan [prosedur rilis](verification-27.md).

## Gelombang kelima · 16, 18, 21 dan 38

31 Desember 2026 · Suite Flutter akhir 291/291, analisis bersih pada pemeriksaan integrasi, empat tes web gabungan lulus. API diuji pada database sekali pakai, migrasi gelombang ini dan latihan rollback sampai 0113 lulus dengan enam tanda terima unik. Perubahan skema lain sesudah 0113 tidak termasuk latihan tersebut. Empat tes isolasi dan urutan beban lulus. [Uji skala 38](verification-38.md) gagal pada P95 125,09 detik meskipun seluruh 300 transaksi dan bukti sesuai. Jangan naikkan beban atau memperluas produksi. UAT dan perangkat masih terbuka.

## Gelombang keenam · 38, 39, 34, 04 dan 35

31 Desember 2026 · 2 terverifikasi, 33 berjalan, 4 tertahan. Seluruh tiket sudah dimulai. Analisis Flutter bersih, 293 tes Flutter dan 52 tes Python gabungan lulus lokal. Pemeriksaan Python ditambahkan ke CI. Uji kapasitas terpisah gagal pada ambang 60 detik.

- [38](verification-38.md) · P95 pembanding 78,43 detik. Pengujian berhenti di 1.000 akun.
- [39](verification-39.md) · Tema adaptif pada shell dan kajian iOS. Beranda layanan dan kamera tetap terang. Lanjutkan [UAT malam](physical-checklist.md).
- [34](verification-34.md) → [04](verification-04.md) → [35](verification-35.md) · Alat keputusan diuji dengan data sintetis termasuk penghentian tahap 50%. Bukti staging dan lapangan serta persetujuan manusia masih dibutuhkan sebelum pilot. Evaluasi 14 hari dan kapasitas yang memadai diperlukan sebelum perluasan. Tidak ada distribusi.

## Gelombang ketujuh · audit, sinkronisasi dan serah terima

1 Januari 2027 WIB. [Audit 39 tiket](audit-wave7.md) menghasilkan 62/78 poin implementasi (79,5%) dengan bobot sama. Sebanyak 23 tiket mencapai cakupan teknis utama dan 16 parsial. Angka ini tidak mengukur jam kerja. [Persyaratan produksi](production-checklist.md) yang disahkan untuk satu kandidat masih 0/12. Status formal tetap 2 terverifikasi, 33 berjalan dan 4 tertahan.

- [Sinkronisasi](verification-38.md) · 35 tes terarah lulus, mencakup tiga tes unit yang juga tercatat di regresi. Standar 1.000/300 tetap gagal P95. Tidak ada perubahan poin tiket 38.
- [Regresi](regression-wave7.md) · 304 tes web, 65 tes Python tanpa DB dan 293 tes Flutter lulus. Tujuh tes alat Android termasuk dalam 65 tes tersebut.
- [Paket Android](android-wave7.md) dan [27 skenario fisik](android-wave7-field.csv) · APK/AAB sintetis hanya untuk verifikasi kemasan. Kandidat resmi, pengujian perangkat dan keputusan manusia masih terbuka. Tahan pilot dan distribusi.
- Backend awal 724 lulus, 4 gagal, 3 dilewati. Empat kegagalan lulus pada uji ulang terarah 9/9. Redis dan WebAuthn lulus terpisah. [Beban 50 akun](verification-24.md) gagal lalu lulus saat diulang di host bersama. Seluruh suite belum diulang pada revisi akhir.

## Gelombang kedelapan · 1 Januari 2027 WIB

[Audit 39 tiket](audit-wave8.md) · 64/78 poin implementasi (82,1%). Tiket 12 dan 39 masing-masing bertambah satu poin. Status formal tetap 2 terverifikasi, 33 berjalan, 4 tertahan. Sebanyak 0/12 kelompok persyaratan produksi telah disahkan.

- [P0](p0-wave8.md) · penghubung sintetis jurnal, diagnostik serta penanganan masuk dan pulang lintas tanggal.
- [P1 dan P2](p1-wave8.md) · tema, kamera, GPS, panel kesehatan dan pemeriksaan transaksi lintas tahap.
- [Regresi staging](integration-wave8.md) · 301 Flutter, 310 web, 75 tanpa DB, 20 keamanan dan 28 integrasi lulus. Cakupan bertumpang tindih. Bootstrap baru menolak kredensial yang tidak bisa diterima saat login. Akun yang sudah ada tidak diubah.
- [Sinkronisasi](verification-38.md) · 36 tes terarah lulus. P95 pool 27,31 detik, standar 72,27 detik. Tahan kenaikan tingkat dan rilis.

## Gelombang kesembilan · 1 Januari 2027 WIB

[Audit 39 tiket](audit-wave9.md) · 64/78 poin implementasi (82,1%), 0/12 kelompok produksi disahkan. Dua tiket terverifikasi, 33 berjalan dan 4 tertahan. Penguatan bukti lokal tidak memenuhi persyaratan lapangan yang masih terbuka.

- [Kapasitas](verification-38.md) · Pool API 24,52 detik, standar 85,94 detik. Tahan perluasan dan rilis.
- [Keamanan](security-wave9.md) · Diagnostik dan evaluasi biometrik per kelompok diuji tanpa mengaktifkan pengumpulan produksi.
- [Pemulihan](recovery-wave9.md) · Salinan lokal kedua dan rollback API lulus, pengujian lintas host masih terbuka.
- [Kesiapan rilis](release-wave9.md) · 306 tes Flutter, 13 tes API peran dan 83 tes unit lulus. Paket simulasi tidak menjadi bukti UAT. Kandidat resmi tetap diperlukan.

## Gelombang kesepuluh · 1 Januari 2027 WIB

[Audit](audit-wave10.md) · 64/78 poin (82,1%). Belum ada tambahan syarat lapangan yang disahkan. Tahan pilot dan distribusi.
- [Performa](verification-38.md) · Dua urutan pengujian, empat pengukuran. Profil standar tetap gagal. Regresi sinkronisasi 49/49 lulus.
- [Sesi](security-wave10.md) · 32/32 tes lulus setelah koreksi mode monitor. Logout setelah rotasi, validitas MFA dan isolasi organisasi diperiksa.
- [Pemulihan layanan](resilience-wave10.md) · 11 tes gangguan serta 24 tes penyimpanan lulus, tanpa penghentian layanan aktif.
- [Kontrak dan paket simulasi](features-wave10.md) · 16 modul, 90 deklarasi dan 141 pasangan metode serta rute. 307 tes Flutter, 11 tes kontrak dan kit, serta 86 tes tanpa DB lulus. Cakupan saling tumpang tindih. Gunakan hasil terbaru untuk memeriksa kemasan, bukan sebagai persetujuan UAT.
