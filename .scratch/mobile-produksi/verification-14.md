# Kalender pribadi dan bukti per penugasan

31 Desember 2026 · Codex · mobile 26d28ea dengan perubahan lokal. [Tiket 14](issues/14-absensi-pribadi.md) bergantung pada [tiket 31](verification-31.md).

## Implementasi

- Riwayat tetap berupa daftar dengan ringkasan server. Kalender opsional meminta seluruh halaman pada rentang bulan lewat /attendance/records/me dan menghitung catatan per tanggal bertugas. Catatan dengan ID berbeda pada hari yang sama tetap terpisah. Kolom kosong tidak menentukan Alpa. Gunakan `--dart-define=ATTENDANCE_CALENDAR=false` untuk menyembunyikan kalender saat build tanpa menghapus daftar.
- Perincian memakai /attendance/records/{id}/timeline. Nomor peristiwa berbeda dari nomor absensi. Waktu ditampilkan dalam zona perangkat. Status penerimaan, verifikasi, tinjauan dan penolakan dibedakan. Bukti Saya tetap memakai perlindungan arsip pribadi. Tidak ada perluasan akses foto atau data lokal.
- Pengajuan jam pulang yang hilang tetap melalui checkout-corrections ketika server menyatakan missing_check_out. Dari Rincian bukti, Ajukan klarifikasi membuka formulir klarifikasi khusus record_id. API klarifikasi memeriksa pemilik, penugasan, tenggat dan pengajuan yang sudah ada. Fitur ini bergantung pada modul klarifikasi yang ditambahkan bersamaan di ruang kerja. Tidak ada endpoint baru oleh tiket 14. Pengajuan berbeda dari persetujuan perubahan jam.
- Alur pengambilan absensi normal tidak berubah.

## Bukti otomatis

Dari mobile, 15 tes terfokus lulus. Analisis Flutter pada enam berkas terkait bersih. Uji widget baru memakai penyedia sintetis untuk kalender dan timeline. Dua shift pada tanggal 26 ditampilkan terpisah. Tanggal 27 yang kosong tidak menampilkan Alpa meski jam pulang shift malam terjadi tanggal 27. Entri malam membuka nomor bukti malam, status koreksi tertunda dan ditolak serta formulir dengan nomor absensi malam.

```sh
flutter test --no-pub -r expanded test/features/attendance/attendance_history_screen_test.dart test/features/attendance/attendance_history_controller_test.dart test/features/attendance/clarifications_screen_test.dart
flutter analyze --no-pub lib/features/attendance/data/personal_calendar.dart lib/features/attendance/presentation/attendance_history_screen.dart lib/features/attendance/presentation/history_calendar.dart lib/features/attendance/domain/entities/attendance_record.dart lib/features/attendance/presentation/clarifications_screen.dart test/features/attendance/attendance_history_screen_test.dart
```

## Masih terbuka

Pada staging dengan akun sintetis, cocokkan nomor peristiwa setelah sinkronisasi dan pengiriman ulang, periksa batas dua bulan dan riwayat lebih dari satu halaman, akses lintas akun, serta hasil klarifikasi dan penolakan dari server. Lakukan T08 dan T09 pada [lembar verifikasi fisik](physical-checklist.md). Pengukuran 15 detik pada perangkat tetap mengikuti tiket 31. Belum ada klaim lulus perangkat, staging atau pilot.
