# Tiket 20 — izin administrasi dan pemulihan perangkat

31 Desember 2026 · Pemeriksa teknis Codex · basis server 0bab090 dengan perubahan lokal. [Tiket](issues/20-akses.md) · [Prasyarat 02](verification-02.md) · [Dependensi](dependency-map.md)

## Matriks akses yang diuji

| Peran atau keadaan | Hasil yang harus dipertahankan |
| --- | --- |
| Petugas | Bisa melaporkan kehilangan sendiri dari sesi perangkat yang sah. Direktori admin ditolak. Transfer mandiri mengharuskan persetujuan dari ponsel lama. Pengulangan dalam 30 hari diarahkan ke pemulihan. |
| Supervisor | Di Pusat keamanan → Peramban dan sesi → Manajemen Perangkat, lihat bawahan langsung aktif atau ditangguhkan. Lingkup lokasi supervisor bila ada membatasi lokasi utama bawahan. Tanpa lokasi terikat, tetap berlaku hubungan atasan langsung dalam organisasi. Supervisor dapat meneruskan satu laporan beralasan per ikatan ke HR. Tidak dapat menangguhkan, mencabut atau menyetujui melalui peran ini. |
| Admin lokasi | Hak lokasi sendiri tidak memberikan hak pemulihan. Tidak ada peran atau delegasi baru. |
| HR | Di Akun & Hak Akses → Manajemen Perangkat, lihat Laporan Supervisor, tangguhkan akses segera bila perlu, periksa permintaan pengganti dan bukti identitas. Pencabutan dan keputusan memerlukan MFA baru. Peran HR organisasi lain tidak bisa membaca atau mengubah ikatan. Akun Super Admin dilindungi. |
| Super Admin | Tindakan yang memerlukan MFA memakai kunci akses baru. Persetujuan tetap terikat identitas, instalasi tertentu, status dan masa berlaku. |
| Pelapor, pemilik, peninjau | Pemilik atau pelapor tidak dapat memutuskan pemulihan sendiri. Server memeriksa kembali bukti wajah dan keaktifan sebelum menyetujui. Keputusan kedua ditolak. |

## Bukti dan interpretasi

- **Q53** · Lokasi adalah kantor utama. Kontak terakhir berasal dari bukti instalasi, sinkronisasi dari waktu konsumsi izin absensi luring pada ikatan dan petugas yang sesuai. Waktu ini tidak menyatakan persetujuan transaksi. Risiko APK merupakan observasi akun terakhir selama 30 hari. Data tanpa pengamatan ditampilkan sebagai belum tersedia. Tidak ada pengumpulan IMEI, nomor seri, MAC atau penayangan kunci maupun foto.
- **T03** · Laporan supervisor merupakan rujukan ke HR. Akses tidak berubah sampai tindakan penangguhan atau laporan kehilangan terverifikasi. Sesudah penangguhan, akses dan refresh perangkat lama ditolak, sesi web terpisah tetap aktif.
- **T18** · Dua organisasi sintetis dan dua kantor. Verifikasi daftar kosong atau penolakan, data dan jumlah audit ikatan tidak berubah pada aksi terlarang, serta unduhan lintas organisasi/lokasi tidak memberikan CSV. Matriks laporan diuji terpisah dari hak pemulihan.
- **R6** · Alasan laporan dicatat di audit. Status verifikasi dan keputusan dapat diperiksa tanpa membuka biometrik. Permintaan hanya dapat diaktifkan oleh instalasi yang disetujui. Pemberitahuan menggunakan kontak terverifikasi, antrean, deduplikasi dan pengiriman ulang dengan pengirim sintetis. Rekonsiliasi gangguan kehadiran tetap melalui [alur darurat](verification-03.md).
- Tidak ada migrasi database. Gunakan API baru sebelum web baru agar status verifikasi tersedia. Jika rollback diperlukan, hentikan penggunaan aksi baru di web, pertahankan riwayat dan perlindungan server. Tidak ada deployment atau pengiriman email nyata.

## Verifikasi lokal

Pakai PostGIS sementara dengan data sintetis. Jalankan dari akar repositori. Putaran tes berikut memiliki kasus beririsan dan tidak dijumlahkan.

- Regresi akhir 14 lulus dengan 2 peringatan deprecasi. Termasuk pemulihan, penolakan peninjau yang juga melapor, perlindungan Super Admin, penghentian kerja, pencabutan ikatan, risiko APK dan sesi web.
- Web 29 lulus pada tiga berkas, TypeScript tanpa galat. Dua fixture lama kini menyertakan status bukti terverifikasi. Kasus negatif terpisah memeriksa ketiadaan MFA, independensi atau bukti.
- Ekspor, sinkronisasi dan audit 13 lulus. Pemeriksaan terarah hak ekspor dan lokasi 3 lulus.
- Pemulihan, notifikasi dan pengakhiran kerja 10 lulus. Regresi awal sebelumnya 33 lulus dan 1 gagal saat status employment_exits kosong. Implementasi penghentian kerja di ruang kerja diperbarui secara terpisah saat pengujian berjalan. Uji ulang memakai status handover dan lulus.

```sh
scripts/test-isolated.sh tests/test_device_replacements.py tests/test_device_sessions.py tests/test_device_proofs.py tests/test_device_migration.py tests/test_tenant_isolation.py
scripts/test-isolated.sh tests/test_reports_api.py::test_attendance_report_grouping_scope_and_csv_export tests/test_attendance_continuity.py tests/test_photo_exports.py tests/test_audit.py::test_denied_export_has_safe_correlated_audit
scripts/test-isolated.sh tests/test_reports_api.py::test_attendance_report_enforces_role_and_scope tests/test_reports_api.py::test_report_rights_by_role tests/test_reports_api.py::test_rekap_office_scope_and_filtered_pending
scripts/test-isolated.sh tests/test_device_proofs.py::test_terminated_employee_cannot_reuse_registered_device tests/test_device_replacements.py tests/test_dashboard_pilot.py::test_staging_recovery_with_web_passkey tests/test_web_security.py::test_notices_are_atomic_deduplicated_and_retried tests/test_web_security.py::test_device_enrollment_queues_verified_channel_only -r f
scripts/test-isolated.sh tests/test_device_replacements.py tests/test_device_proofs.py tests/test_employment.py::test_exit_revokes_device_bindings tests/test_employment.py::test_immediate_exit_handover tests/test_apk_security.py::test_apk_rollout_scope_and_replay tests/test_dashboard_pilot.py::test_staging_recovery_with_web_passkey tests/test_device_sessions.py::test_migrated_sessions_and_legacy_reset
(cd frontend && node_modules/.bin/vitest run src/components/settings/{device-management,browser-sessions,user-management}.test.tsx && node_modules/.bin/tsc --noEmit --incremental false)
```

## Batas penutupan

Tiket 02 masih berjalan. Uji otomatis tidak menggantikan pilot migrasi, perangkat Android fisik, validasi independen biometrik, pengiriman ke kotak surat sebenarnya atau persetujuan rilis. Tidak ada aktivasi hak khusus bagi admin lain. Q55 untuk pengaturan fitur, versi minimum, pemantauan dan pusat bantuan tetap mengikuti tiket terkait.
