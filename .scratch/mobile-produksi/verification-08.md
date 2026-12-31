# Verifikasi tiket 08 · Keamanan sesi Android

31 Desember 2026 · Pemeriksa otomatis Codex · Induk 0bab090, mobile 26d28ea dengan perubahan lokal. Flutter 3.50.1, SDK 37, macOS. [Tiket](issues/08-keamanan.md) · [Progres](progress.md) · [Staging](../../docs/mobile-staging.md)

## Cara kerja

- [SessionGuard](../../mobile/lib/app/session_guard.dart) menutup navigator dan dialog saat aplikasi tidak aktif. Sentuhan, roda gulir dan tombol fisik mengulang penghitung. Sinkronisasi dan respons API tidak mengulangnya. Aplikasi terkunci pada 15 menit, jam mundur atau pemulihan sesi setelah proses berhenti. Pengguna bisa memakai biometrik, kunci layar sistem yang didukung perangkat atau masuk ulang. Pembatalan tetap mengunci layar.
- [MainActivity](../../mobile/android/app/src/main/kotlin/com/smartattendance/employee/MainActivity.kt) menerapkan FLAG_SECURE pada seluruh jendela Android. Android 13 ke atas juga menonaktifkan tangkapan layar aplikasi terbaru. Uji dampaknya pada berbagi layar bantuan. Ekspor bukti dan perubahan akses perangkat meminta verifikasi lokal lagi. Pelaporan perangkat hilang tetap dapat menangguhkan sesi tanpa verifikasi tambahan.
- [Penyimpanan](../../mobile/lib/core/storage/secure_token_storage.dart) memakai satu nilai terenkripsi untuk pasangan token dan profil. Mutasi pertama memindahkan nilai lama. Logout menulis objek kosong sebelum pembersihan kunci lama dan permintaan server. Gangguan jaringan saat refresh mempertahankan kredensial. Penolakan refresh membuang sesi dan mengunci akses arsip. Antrean dan kunci bukti tetap ada.
- Login mengganti profil lama. Pergantian identitas atau logout membuang cakupan Riverpod serta cache gambar. Preferensi lokasi SOS memakai identitas organisasi dan pengguna. Pilihan lama tanpa pemilik tidak diwariskan. Permintaan API memeriksa asal URL dan pemilik token saat mengulang serta menerima data. Server tetap memeriksa izin dan tenant.
- Arsip pribadi setelah logout normal mengikuti ADR 0025. Hanya pemilik terakhir pada perangkat pribadi dengan verifikasi kurang dari tujuh hari dan autentikasi lokal dapat membuka arsip melalui layar login. Kunci layar bersama tidak membedakan individu. Nonaktifkan arsip pribadi pada perangkat bersama.

## Play Integrity

[Tahap observasi](../../app/services/play_integrity.py) memerlukan DEVICE_PROOFS_ENABLED=true di kedua sisi dan PLAY_CLOUD_PROJECT_NUMBER saat build. Nomor proyek bersifat publik. Di server, PLAY_INTEGRITY_ACCESS_TOKEN_FILE menunjuk berkas token OAuth berumur pendek dengan cakupan Play Integrity yang diperbarui oleh penyedia kredensial eksternal. Jangan memasukkan token dalam APK atau repositori. Server perlu akses keluar ke playintegrity.googleapis.com. Staging Docker lokal tetap terisolasi tanpa akses ini.

Server meminta sinyal saat register, activate dan login setelah fitur dikonfigurasi. Setelah memeriksa tanda tangan Keystore, server memeriksa hash tantangan, paket dan usia hasil dekode. Audit hanya menambahkan kategori device.integrity.*. Kegagalan layanan atau sinyal hilang tidak menolak akses sendiri. Kebijakan APK, GPS dan pencabutan tetap berlaku. Kosongkan konfigurasi berkas token untuk menghentikan observasi. Jangan menaikkan kebijakan pemblokiran sebelum evaluasi Android lama, aplikasi termodifikasi dan emulator yang diizinkan.

## Hasil yang dapat diulang

Jalankan dari akar proyek. Skrip server membuat PostGIS tmpfs sekali pakai dan tidak memakai basis data aplikasi.

```bash
(cd mobile && flutter test --no-pub --reporter expanded)
scripts/test-isolated.sh tests/test_play_integrity.py tests/test_apk_security.py tests/test_device_sessions.py tests/test_device_proofs.py tests/test_device_replacements.py tests/test_policy_runtime.py
scripts/test-isolated.sh tests/test_tenant_isolation.py
```

- Flutter lulus 183 tes. Analisis Dart 15 berkas yang diubah bersih. Termasuk 14:59, 15:00, jam mundur, pemulihan, pembatalan, refresh ditolak, isolasi antrean, pergantian pengguna saat 401 dan penolakan domain lain.
- Server lulus 47 tes pada rangkaian pertama. Setelah penambahan satu skenario registrasi, ketiga tes Play Integrity lulus saat dijalankan ulang terpisah. Dua tes di antaranya sudah dihitung pada putaran pertama. Respons Google disimulasikan. Peringatan deprekasi dependensi pengujian masih ada.

- Isolasi tenant lulus 10 tes terpisah. Total server 58 skenario unik.

## Build dan pemeriksaan di HP

Gunakan direktori tujuan baru untuk salinan bersih. Ulangi build dengan DEVICE_PROOFS_ENABLED=true untuk varian bukti instalasi. Salin APK hasil masing-masing sebelum build berikutnya.

```bash
work=$(mktemp -d)
(cd mobile && python3 scripts/clean_source.py "$work/mobile")
cd "$work/mobile"
flutter pub get --offline --enforce-lockfile
flutter build apk --debug --no-pub --target-platform android-arm64 \
  --dart-define=APP_ENV=staging \
  --dart-define=API_BASE_URL=http://127.0.0.1:18080/api/v1 \
  --dart-define=DEVICE_PROOFS_ENABLED=false
```

[Direktori artefak lokal](../../dist/mobile/ticket-08/) · [Checksum](../../dist/mobile/ticket-08/SHA256SUMS) · [Manifes 251 berkas](../../dist/mobile/ticket-08/SOURCE.sha256). Kedua APK menggunakan com.smartattendance.employee.staging 1.0.0+10 minimum API 24 dan saling menggantikan. Gunakan staging-local-debug.apk untuk konfigurasi tiket 25. Gunakan staging-proofs-debug.apk hanya dengan server yang mengaktifkan bukti perangkat dan instalasi terdaftar atau registrasi terverifikasi. Keduanya tanpa nomor proyek Google. Tidak ada rilis produksi.

ADB tidak menemukan perangkat. Pemeriksa Android dan keamanan perlu mencatat model, versi OS, hash APK dan hasil berikut dengan akun sintetis.

1. Pada Android 7 dan Android 13+, periksa tangkapan layar, perekaman dan pratinjau saat identitas, kamera, arsip dan dialog terbuka. Tidak boleh terlihat isi sensitif.
2. Uji 14:59 dan 15:00 di depan dan latar belakang, mulai ulang, batalkan biometrik, coba PIN sistem serta perangkat tanpa kunci. Verifikasi login ulang dan tidak ada akses lewat tombol kembali.
3. T13 dan T15–18 mencakup antrean luring, pencabutan dari server, pembaruan versi, pergantian dua akun beda organisasi, notifikasi, ekspor dan arsip. Cocokkan ID dan jumlah bukti sebelum dan sesudah. Pastikan akses lintas akun ditolak dan tidak ada salinan otomatis di galeri.
4. Pada lingkungan uji terhubung yang disetujui, ulangi dengan Play Integrity asli, layanan Google tidak tersedia, perangkat lama, opsi pengembang aktif dan emulator uji. Periksa hanya kategori audit. Jangan menyimpan data wajah, token atau GPS dalam laporan.
