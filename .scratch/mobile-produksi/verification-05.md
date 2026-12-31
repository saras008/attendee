# Tiket 05 — pemulihan alur absensi

Berjalan · Pemeriksa teknis Codex · server 0bab090 dan mobile 26d28ea dengan perubahan lokal. [Tiket](issues/05-absensi.md) · [Matriks](test-matrix.md) · [Progres](progress.md)

## Lanjutan Q11 · Notifikasi saat aplikasi ditutup

[APK staging ARM64 terbaru](../../dist/mobile/ticket-05/reminders/staging-reminders-debug.apk) · [Manifes](../../dist/mobile/ticket-05/reminders/SOURCE.sha256) · [Checksum](../../dist/mobile/ticket-05/reminders/SHA256SUMS)

APK ini menggantikan APK awal untuk uji Q11. SHA-256 `812c1b2a9acfa0b01318af330044c652227f2a21fbf9f30d93c0b85b4cf18269`. Sebanyak 266 berkas sesuai manifes. APK memuat CheckoutReceiver dan izin notifikasi, boot serta alarm presisi. Analisis 8 berkas Dart bersih dan 81 tes Flutter lulus.

1. Di beranda aktifkan notifikasi. Untuk waktu presisi, izinkan **Alarm dan pengingat** di Android. Tanpa akses ini aplikasi memakai alarm biasa yang bisa ditunda OS. Jika notifikasi ditolak, panduan beranda tetap tersedia.
2. Setelah masuk disahkan, aplikasi menjadwalkan waktu absolut akhir shift dikurangi 15 menit dan ditambah 15 serta 60 menit. Slot yang sudah lewat dilewati. Alarm dapat membangunkan proses saat aplikasi tidak berjalan. Ketuk notifikasi untuk membuka aplikasi melalui layar normal dan perlindungan sesi.
3. Alarm dibatalkan saat pulang diterima atau menunggu tinjauan, saat tidak ada catatan aktif, keluar akun atau berganti pemilik. Pengajuan pulang yang ditolak tetap diingatkan. Saat jaringan gagal, jadwal terakhir yang dikonfirmasi tetap digunakan. Pekerja berkala menyelaraskan catatan sendiri ketika jaringan tersedia. Perubahan dari perangkat lain atau antrean luring baru diketahui sesudah sinkronisasi.
4. Penerima nonpublik memeriksa identitas jadwal acak dan penanda pengiriman, lalu memperbarui satu notifikasi privat tanpa nama, lokasi atau bukti. Penyimpanan lokal berisi sidik identitas akun dan organisasi, waktu akhir, versi dan status alarm. Tidak ada token di alarm. Setelah boot, pembaruan aplikasi, perubahan jam dan pemberian akses presisi, penerima menjadwalkan kembali slot mendatang.

Hasil T11a pada emulator Pixel 7 API 36 dengan izin notifikasi dan alarm presisi aktif. Dalam tiga skenario terpisah, akhir shift sintetis diatur agar setiap pemicu jatuh 18 detik setelah penjadwalan. Proses aplikasi uji sudah tidak ada sebelum pemicu. Android menampilkan satu notifikasi dengan ID 5011 pada setiap skenario. Penanda slot −15, +15 dan +60 masing-masing 1, 2 dan 4. Pemanggilan jalur pembaruan pekerja dengan hasil tanpa catatan aktif menghapus notifikasi pada ketiga skenario. Pada uji pulang sebelum pemicu pertama, jumlah alarm terpasang turun dari 3 menjadi 0 dan tidak ada notifikasi sesudah waktu pemicu. Uji memakai komponen alarm asli dan respons absensi sintetis, tanpa menunggu satu shift penuh atau siklus otomatis WorkManager.

Ulangi pengujian dari akar repositori dengan Flutter dan adb di PATH pada emulator ARM64 Android API 36 sekali pakai. Ganti serial sesuai emulator. [Skrip uji](checkout-probe.sh) membuat APK uji sintetis dengan ID terpisah di direktori sementara. APK uji tidak untuk distribusi.

```sh
(cd mobile && flutter test --no-pub --reporter expanded test/features/attendance test/features/home test/session_guard_test.dart test/widget_test.dart test/core/sync)
bash .scratch/mobile-produksi/checkout-probe.sh emulator-5586
```

## Hasil dan batas bukti awal

| Kasus | Perilaku dan verifikasi lokal |
| --- | --- |
| T10 GPS | Panel kamera menampilkan akurasi, perkiraan jarak bila target tersedia, dan panduan. Pencarian berakhir saat mencapai akurasi efektif atau 30 detik setelah izin diberikan. Stream sintetis membuktikan penghentian langganan walau pembacaan buruk terus masuk. PostGIS membedakan 99,99 m dan 100,01 m pada radius 100 m. Keputusan tetap di server. |
| T11 wajah | Kamera absensi mengambil foto asli bertahap, tiga untuk kedipan dan dua untuk senyum atau menoleh. Uji Flutter memeriksa jumlah langkah. Uji simulasi server memeriksa penolakan ketiga, HTTP 429 pada sesi lama dan baru, akses akun tetap tersedia dan sesi kembali di detik ke-61. Aplikasi mengarahkan ke supervisor dan HR. Jeda wajah tidak memicu antrean baru. |
| Q10 tanpa jadwal | Pada kebijakan berversi, aktifkan allow_unscheduled_attendance melalui persetujuan versi kebijakan. Default nonaktif. Wajah dan geofence wajib. Pengajuan memerlukan alasan, posisi di dalam area dan wajah terverifikasi, lalu menunggu persetujuan. Uji keputusan server terpisah dari uji posisi. Kebijakan lama tanpa versi dan alur pengemudi perlu verifikasi tersendiri. |
| Q11 pulang | Pengingat di beranda aktif menggunakan waktu akhir shift absolut pada −15, +15 dan +60 menit. Uji lintas tengah malam mencakup batas inklusif, sesudah batas, sudah pulang dan tinjauan tertunda. Status Belum check-out menggunakan batas server. Jam tidak diisi otomatis. |
| Koreksi | Setelah muat ulang riwayat, pilih Belum check-out, isi waktu lokal perangkat, alasan dan referensi bukti yang dapat diperiksa. Tidak ada unggah berkas. Server menolak waktu tidak valid dan permintaan ganda. Peninjau independen memeriksa bukti lewat API. Persetujuan memeriksa periode, serah terima, istirahat dan menghitung ulang durasi. |
| Q13 dan Q77 | Uji tanpa izin luring mengarah ke supervisor tanpa submit. Regresi alur darurat menguji lingkup organisasi, lokasi dan tinjauan independen. Lihat [tiket 03](verification-03.md) dan [tiket 29](verification-29.md) untuk batas pengujian sebelumnya. |

## Hasil eksekusi lokal

- Regresi server 45 lulus dengan 66 peringatan termasuk deprecasi SQLAlchemy. Setelah pemeriksaan tambahan untuk benturan jam pulang dan usia GPS, empat tes terarah di test_attendance_recovery.py lulus dengan 10 peringatan. Kedua putaran memiliki kasus yang sama sehingga jumlahnya tidak dijumlahkan.
- Flutter 75 lulus. Analisis 13 berkas Dart dan pemeriksaan TypeScript lulus. Build Android debug berhasil dengan peringatan plugin. Seluruh 262 masukan cocok dengan manifes. SHA-256 APK `06a4b2be43425eff6773c14cd0e43b38da1d7e49f9f5c4dce68f6c7a0f102fe2`.

## Reproduksi

PostGIS sementara, data sintetis, tanpa akses database pengembangan dan produksi. Jalankan dari akar repositori.

```sh
scripts/test-isolated.sh tests/test_attendance_recovery.py tests/test_attendance_units.py tests/test_attendance_api.py tests/test_attendance_continuity.py tests/test_face_privacy.py tests/test_policy_versions.py
(cd frontend && node_modules/.bin/tsc --noEmit --incremental false)
(cd mobile && flutter test --no-pub --reporter expanded test/core/error/app_exception_mapper_test.dart test/features/biometric test/features/attendance test/features/home)
work=$(mktemp -d)
(cd mobile && python3 scripts/clean_source.py "$work/mobile")
(cd "$work/mobile" && flutter pub get --offline --enforce-lockfile && flutter build apk --debug --no-pub --target-platform android-arm64 --dart-define=APP_ENV=staging --dart-define=API_BASE_URL=http://127.0.0.1:18080/api/v1 --dart-define=DEVICE_PROOFS_ENABLED=true --dart-define=DEVICE_REPLACEMENT_ENABLED=true)
```

[APK awal sebelum alarm Android](../../dist/mobile/ticket-05/staging-attendance-debug.apk) · [Manifes](../../dist/mobile/ticket-05/SOURCE.sha256) · [Checksum](../../dist/mobile/ticket-05/SHA256SUMS). Endpoint loopback untuk uji lokal dengan penerusan port 18080.

## Pemeriksaan lapangan yang masih terbuka

- Uji perangkat Android sasaran dengan izin ditolak, kondisi dalam ruangan, GPS lambat, posisi di batas, dan perubahan lokasi selama pengambilan foto. Jarak hanya ditampilkan bila sesi menyediakan titik acuan. Jalur lama tanpa kamera hanya menerima panduan kesalahan.
- Uji kamera fisik untuk semua gerakan dan pengiriman beberapa frame. Ikuti persetujuan, validasi independen dan pembatasan produksi tiket 29. Uji ini belum menetapkan akurasi biometrik.
- Uji perangkat fisik untuk shift malam penuh, reboot, mode hemat daya, pencabutan izin dan pembatasan pabrikan. Setelah Paksa berhenti dari pengaturan Android, buka kembali aplikasi. Uji emulator tidak menjamin ketepatan pengiriman pada seluruh perangkat.
- Uji pilot dari aktivasi versi kebijakan sampai persetujuan tanpa jadwal. Peninjau koreksi saat ini menggunakan API sesuai kontrak di tiket. Periksa referensi bukti secara manual dan cocokkan hasil dengan HR sebelum penggajian.
- Untuk menghentikan pengajuan tanpa jadwal, terbitkan versi dengan izin nonaktif. Pertahankan catatan, antrean dan audit. Jangan menghapus koreksi tertunda saat rollback.

[Catatan verifikasi perangkat Android fisik](physical-05.md) · Hasil perangkat fisik dilacak terpisah dari emulator.
