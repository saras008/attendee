# Tiket 03 — pemulihan setelah koneksi terputus

Berjalan · 31 Desember 2026 · Pemeriksa otomatis Codex. Basis repositori 0bab090 dan mobile 26d28ea beserta perubahan lokal. [Progres](progress.md) · [Tiket](issues/03-luring.md)

## Hasil dan batas pengujian

Seluruh 201 tes Flutter lulus. Analisis Dart terarah bersih. Server lulus 55 tes dengan 62 peringatan pada PostGIS sementara di Docker, menggunakan data sintetis. Tidak ada penerapan produksi.

| Kasus | Hasil otomatis |
| --- | --- |
| T04–05 | Bukti absensi dengan izin valid masuk jurnal terenkripsi sebelum pengiriman. Pembaca baru memulihkan antrean dan layar checklist memulihkan draf saat dibuka kembali. Ini simulasi pembukaan ulang. |
| T06–07 | Respons hilang lalu kirim ulang identik menghasilkan tanda terima yang sama. Uji paralel memeriksa satu penerimaan. Perubahan muatan batch baru dengan ID sama ditolak 409. Catatan lama tanpa digest hanya bisa dibandingkan lewat daftar ID peristiwa bila tersedia. |
| T13 dan T17 | Antrean dipisahkan menurut pemilik dan ikatan perangkat. Pergantian akun menghentikan pemrosesan milik sesi lama. Kunci hilang menghentikan pembacaan tanpa membuat kunci pengganti untuk berkas yang ada. |
| T14 | Pengguna menyiapkan izin sekali pakai saat daring. Batasnya waktu terawal kedaluwarsa tantangan wajah atau sesi. Bukti kedaluwarsa menunggu penanganan manual. |
| T15 | Setelah pencabutan, sinkronisasi biasa ditolak 401. Bukti tetap terpisah dan jalur darurat memerlukan persetujuan pengawas independen. Jangan hapus data aplikasi atau kunci saat pemulihan. |

Siklus mengutamakan SOS, absensi, operasi lama, patroli, driver, kebersihan dan tinjauan foto. Kegagalan satu antrean tidak membatalkan yang lain. SOS tertunda belum diterima petugas, gunakan telepon untuk keadaan darurat. Tanda terima absensi belum tentu berarti disetujui.

Pilihan implementasi yang perlu dievaluasi saat pilot mencakup ambang prioritas 23 jam untuk operasi lama dan batas baca 24 jam untuk cache tugas, rute dan shift. Batas baca tidak memperpanjang izin. Aplikasi aktif mencoba saat jaringan tersedia, saat kembali aktif dan setiap 45 detik. Interval ini tidak menjamin P95.

## Reproduksi dari akar proyek

```sh
scripts/test-isolated.sh tests/test_attendance_continuity.py tests/test_attendance_api.py tests/test_sync_timestamp_compatibility.py tests/test_driver_offline.py tests/test_guard_routes.py tests/test_cleaning_area_assignments_api.py
(cd mobile && flutter test --no-pub --reporter expanded)
work=$(mktemp -d)
(cd mobile && python3 scripts/clean_source.py "$work/mobile")
cd "$work/mobile" && flutter pub get --offline --enforce-lockfile &&
  flutter build apk --debug --no-pub --target-platform android-arm64 --dart-define=APP_ENV=staging --dart-define=API_BASE_URL=http://127.0.0.1:18080/api/v1 --dart-define=DEVICE_PROOFS_ENABLED=true --dart-define=DEVICE_REPLACEMENT_ENABLED=true
```

[APK debug staging ARM64](../../dist/mobile/ticket-03/staging-offline-debug.apk) · [Manifes sumber](../../dist/mobile/ticket-03/SOURCE.sha256) · [Checksum](../../dist/mobile/ticket-03/SHA256SUMS). Artefak lokal. Ikuti [panduan staging](../../docs/mobile-staging.md) dengan USB dan `adb reverse tcp:18080 tcp:18080`. Server uji harus mengaktifkan bukti perangkat dan model wajah. Konfigurasi bawaan tiket 25 belum mencukupi.

## Penerimaan yang tersisa

ADB belum mendeteksi HP. Pada Android 7 dan 13+, termasuk perangkat RAM 3 GB dengan penghemat baterai, siapkan izin daring, ambil foto, putus jaringan setelah penyimpanan dan setelah server menerima sebelum respons tiba. Paksa tutup, reboot, buka aplikasi, pulihkan jaringan dan ulangi ID. Suntikkan kegagalan sementara pada foto sambil mengirim SOS. Cocokkan setiap ID dengan satu efek server dan periksa pemisahan akun serta pencabutan. Catat waktu dari koneksi pulih saat aplikasi aktif hingga tanda terima per sampel sesuai [matriks](test-matrix.md). Target P95 ≤60 detik belum diukur.

[08](issues/08-keamanan.md) masih memerlukan verifikasi perangkat. [30](verification-30.md) sudah membuktikan pengulangan transaksi dan pemulihan backup terenkripsi secara lokal. Pemulihan objek nyata, ketahanan lintas host dan target produksi belum diverifikasi.
