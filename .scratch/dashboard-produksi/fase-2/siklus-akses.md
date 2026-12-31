# Akses dan masa kerja · 25, 26 dan 27

31 Desember 2026 · Salinan kerja 0bab090 · Pemeriksaan lokal Codex, data sintetis · [ADR 0032](../../../docs/adr/0032-periode-kerja-dan-akses.md)

Buka Karyawan → detail → Penugasan sebagai HR organisasi. [Panel](../../../frontend/src/components/employees/employment-review.tsx) dan [API](../../../app/api/v1/endpoints/employment.py) memisahkan data per organisasi. Akun lokasi saja, pengguna lintas organisasi, Super Admin serta akun baca saja tidak memperoleh daftar verifikasi HR. Identitas, kontrak dan akses tetap terpisah.

## 25 · Tinjauan akses

Sebelumnya mutasi hanya menghitung pemberian lokasi lama. [Layanan akses](../../../app/services/employment_access.py) mencabut peran eksplisit pada lokasi yang dilepas dan memutus sesi jika ada peran yang dicabut. Peran organisasi dan lokasi lain tetap berlaku. Tidak ada pemberian otomatis di tujuan. Perubahan akses sensitif mengikuti mekanisme tinjauan independen. Lihat perbandingan sebelum dan sesudah pada pratinjau mutasi, konfirmasi profil dan [dialog peran](../../../frontend/src/components/settings/account-role-dialog.tsx). Riwayat akun merekam pencabutan.

[Laporan harian](../../../app/services/employment_review.py) menyimpan temuan per organisasi dan tanggal lokal. Pekerja memeriksa saat mulai lalu tiap pergantian jam. Periksa akses sensitif, profil nonaktif yang masih memiliki akun aktif, lokasi lama, akun tanpa peran, konflik audit, persetujuan dan pelimpahan Driver kedaluwarsa. Ambang 90 hari sejak login terakhir atau pembuatan akun adalah asumsi untuk peninjauan. Tidak ada penonaktifan otomatis berdasarkan laporan. Hasil hari ini dapat mendahului perubahan terbaru. Pelimpahan umum mengikuti [24](../issues/24-delegate.md). Tinjau retensi laporan sebelum rilis.

## 26 · Kesiapan bekerja

Sebelumnya profil hanya melaporkan status ringkas. Sekarang HR melihat periode, tanggal mulai, jabatan, divisi, atasan, lokasi aktif, akun, peran, perangkat pribadi, jadwal, dan registrasi wajah jika diwajibkan kebijakan. Driver juga memerlukan SIM berlaku dan penempatan. HR memeriksa identitas, penempatan, kontrak, dokumen dan kompetensi secara manual. Bukti konfirmasi hanya mencatat versi dan hasil, tanpa isi dokumen. Perubahan profil atau lokasi membatalkan kecocokan verifikasi. Persyaratan kompetensi dan pemeriksaan penugasan tersedia di [23](struktur-impor-kompetensi.md).

Saat kembali, gunakan profil yang sama, perbarui tanggal masuk dan ulangi pemeriksaan. Periode bertambah sekali saat keluar dari status berhenti atau arsip. Akun tetap dinonaktifkan dan peran lama tidak dipulihkan. Verifikasi HR tidak otomatis mengaktifkan akun atau memberikan peran. Daftar ini membantu peninjauan HR dan tidak mengubah aturan absensi atau mengaktifkan biometrik.

## 27 · Pencabutan dan serah terima

Sebelumnya hanya penghentian langsung yang memutus sesi. Gunakan perubahan status untuk berhenti sekarang atau jadwalkan tanggal mendatang. Batasnya pukul 00.00 zona organisasi. Jadwal dapat dibatalkan sebelum efektif. Alihkan peran Super Admin dahulu. [Pemeriksaan akun](../../../app/core/device_sessions.py) menolak autentikasi dan sesi sejak jatuh tempo walau pekerja terlambat. Pekerja memeriksa setiap 30 detik dan memproses setiap penghentian dalam transaksi sendiri. Periksa antrean bila profil belum berubah. Riwayat mencatat waktu efektif. Bukti luring tetap mengikuti [ADR 0010](../../../docs/adr/0010-pencabutan-akses-dan-kehadiran-luring.md).

HR meninjau jadwal sejak tanggal berhenti. Pola, rotasi dan shift harian yang perlu diganti ditampilkan untuk ditindaklanjuti di Penjadwalan Shift. Tugas roster mendatang dapat dialihkan melalui BKO dengan pemeriksaan benturan serta aturan kontrak. Pekerjaan yang sudah dimulai perlu ditinjau petugas. Alihkan bawahan kepada atasan aktif yang berwenang. Antrean persetujuan berbasis atasan mengikuti relasi baru, tanpa menyetujui permintaan otomatis. Kegagalan pengalihan tidak dapat membatalkan transaksi pencabutan yang telah selesai. Penggajian akhir tetap ditangani terpisah.

## Verifikasi dan pemulihan

[Uji integrasi](../../../tests/test_employment.py) mencakup dua peran, organisasi berbeda, tanggal 1 April WIB, pembatalan, proses berulang, keterlambatan pekerja, verifikasi kedaluwarsa, kegagalan pengalihan, pengganti sah, pencabutan perangkat dan riwayat akun. [Uji komponen](../../../frontend/src/components/employees/employment-review.test.tsx) membedakan status manual dan otomatis serta memeriksa konfirmasi tanggal.

```sh
scripts/test-isolated.sh tests/test_employment.py tests/test_employee_identity.py::test_periods_and_rollback tests/test_employees.py::test_termination_revokes_all_sessions_and_requires_explicit_reactivation tests/test_employees.py::test_profile_termination_revokes_access_but_leave_does_not tests/test_employee_identity.py::test_restricted_status_disables_login tests/test_employees.py::test_employee_soft_delete_revokes_access tests/test_independent_review.py::test_independent_role_change tests/test_employees.py::test_unauthorized_termination_leaves_employee_and_session_intact tests/test_phase6_api.py::test_admin_can_replace_user_multi_role_grants tests/test_accounts.py::test_roles_can_be_replaced tests/test_placement_changes.py tests/test_device_sessions.py::test_migrated_sessions_and_legacy_reset tests/test_employees.py::test_stale_active_account_of_terminated_employee_is_blocked tests/test_account_eligibility.py
```

[Migrasi 0100](../../../migrations/versions/0100_employment_exits.py) berhasil diuji pada PostGIS sementara melalui upgrade, downgrade ke 0099, upgrade ulang dan bootstrap. Sebanyak 21 uji backend lulus dengan dua peringatan deprekasi pytest-asyncio. Kelima uji integrasi siklus kerja lulus lagi setelah penyesuaian daftar shift lintas bulan. TypeScript, lint komponen dan 216 uji antarmuka lulus. Sebelum rilis, verifikasi konfigurasi pekerja, MFA, persetujuan, isolasi akses database dan zona waktu dengan HR di staging. Tidak ada penerapan pilot atau produksi.

Jika terjadi kegagalan, tahan perubahan baru, pertahankan penolakan akses dan rekonsiliasi jadwal dengan audit. Sebelum rollback skema, cabut akses yang jatuh tempo, salin jadwal tersisa dan riwayat secara terlindungi, lalu hentikan pekerja. Downgrade menghapus kedua tabel dan pemeriksaan versi lama tidak mengetahui jadwal penghentian. Jangan menghidupkan kembali akun, peran atau perangkat secara massal.
