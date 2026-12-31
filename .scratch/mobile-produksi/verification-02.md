# Verifikasi tiket 02 · Migrasi akses perangkat

31 Desember 2026 · Pemeriksa otomatis Codex · Revisi induk 0bab090, mobile 26d28ea dengan perubahan lokal. macOS, Flutter 3.50.1, SDK Android 37. Server menggunakan PostGIS tmpfs sekali pakai dengan identitas dan wajah sintetis. [Tiket](issues/02-perangkat.md) · [Panduan staging](../../docs/mobile-staging.md#migrasi-perangkat-per-kelompok) · [Verifikasi sesi 08](verification-08.md)

## Bukti per alur

| Skenario | Hasil otomatis |
|---|---|
| T01 · Transisi | Login dan refresh lama diterima selama masa transisi. Pada tenggat 14 hari, login lama ditolak 403 dan akses serta refresh tidak berlingkup ditolak 401. Aktivasi bertanda tangan mengakhiri akses UUID lebih awal. |
| T01 · Lingkup | Jadwal organisasi lain, kantor lain, jadwal mendatang dan pencabutan izin di antara dua langkah tantangan menolak registrasi. Penonaktifan registrasi mempertahankan login instalasi aktif. |
| T02 · Instalasi ulang dan ponsel kedua | Kunci baru dengan UUID lama maupun instalasi lain ditolak. Transfer terikat persetujuan ponsel lama. Transfer berulang dalam 30 hari dialihkan ke pemulihan HR. |
| T03 · Kehilangan | Laporan kehilangan terverifikasi menangguhkan akses dan menolak refresh lama. Persetujuan HR memerlukan lingkup dan verifikasi tambahan. Pencabutan akses pribadi mempertahankan sesi web berlingkup yang tidak terkait. |
| T15 · Bukti | Sinkronisasi dan pemulihan terkendali diuji di server dengan bukti sintetis. Kehadiran darurat memerlukan tinjauan independen. |
| Pembatasan produksi | Simulasi prod dan production menolak pendaftaran dan permintaan pemulihan meski opsi aktif. Skrip menolak penggantian tanpa bukti dan build penggantian produksi. |
| Aplikasi | Sepuluh skenario baru memakai jembatan Android dan HTTP simulasi. Tantangan yang tidak sesuai ditolak sebelum kamera dan tanda tangan. Penolakan server tidak memicu login UUID. |

## Reproduksi

Jalankan dari akar proyek. Rangkaian pertama diuji awal dengan 40 kasus, disusul lima kasus kontinuitas. Pengujian ulang migrasi dan sesi mencakup satu skenario tambahan untuk upgrade saat tenggang hingga kehilangan. Seluruh 16 tes pada pengujian ulang lulus. Total server 46 kasus unik lulus.

```bash
scripts/test-isolated.sh tests/test_device_migration.py tests/test_device_sessions.py tests/test_device_proofs.py tests/test_device_replacements.py tests/test_web_security.py
scripts/test-isolated.sh tests/test_attendance_continuity.py
(cd mobile && flutter test --no-pub --reporter expanded)
```

Flutter lulus 193 tes. Analisis Dart empat berkas bersih. Ruff lulus untuk test_device_migration.py dan device_sessions.py. Pemeriksaan lebih luas masih melaporkan 38 temuan di empat modul server lain yang disentuh, terutama parameter Depends, alias UTC dan urutan impor. Ada peringatan deprekasi pustaka pengujian dan SQLAlchemy.

## APK

[APK staging migrasi](../../dist/mobile/ticket-02/staging-migration-debug.apk) · [Checksum](../../dist/mobile/ticket-02/SHA256SUMS) · [Manifes sumber](../../dist/mobile/ticket-02/SOURCE.sha256). Verifikasi aapt menghasilkan com.smartattendance.employee.staging, GRM attendance STAGING, 1.0.0+10, minimum API 24. Manifes cocok dengan 252 berkas sumber lokal. APK debug ini memakai jalur USB staging serta identitas paket yang sama dengan tiket 08. Jangan hapus data bila ada bukti tertunda.

```bash
work=$(mktemp -d)
(cd mobile && python3 scripts/clean_source.py "$work/mobile")
cd "$work/mobile"
flutter pub get --offline --enforce-lockfile
flutter build apk --debug --no-pub --target-platform android-arm64 \
  --dart-define=APP_ENV=staging \
  --dart-define=API_BASE_URL=http://127.0.0.1:18080/api/v1 \
  --dart-define=DEVICE_PROOFS_ENABLED=true \
  --dart-define=DEVICE_REPLACEMENT_ENABLED=true
```

## Syarat yang belum terpenuhi

ADB tidak menemukan HP. Ulangi T01–03 dan T15 dengan dua ponsel uji, versi Android lama dan baru, akun sintetis, server yang menyediakan model wajah, kanal notifikasi uji dan HR independen. Cocokkan jumlah bukti sebelum dan sesudah instalasi ulang pada data sintetis yang boleh dibuang. Uji juga masa tenggang dengan jam server terkendali. Jangan memundurkan jam lingkungan operasional.

Compose standar tiket 25 belum menyediakan biometrik. Tidak ada pendaftaran nyata, pengiriman notifikasi eksternal, perubahan produksi atau persetujuan pilot. Penangguhan tetap tersedia melalui perangkat aktif atau HR saat penggantian dijeda. Verifikasi fisik tiket 08 dan persetujuan keamanan masih diperlukan.
