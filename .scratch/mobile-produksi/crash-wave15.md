# Tiket 11 · Integrasi Dart untuk uji Crashlytics staging

**Parsial.** [Paket QA terpisah](../../tools/crash_staging/lib/crash_staging.dart) memakai firebase_core 5.3.0 dan [firebase_crashlytics 6.2.0](https://pub.dev/documentation/firebase_crashlytics/latest/firebase_crashlytics/FirebaseCrashlytics-class.html). Paket ini bergantung pada aplikasi karyawan dalam satu arah. Tidak ada perubahan dependensi atau startup aplikasi karyawan. Paket QA tidak memiliki target native, inisialisasi Firebase, kredensial, atau fungsi unggah.

## Pemeriksaan lokal

Dari direktori proyek dengan Flutter dan dependensi tersimpan di cache, jalankan

```sh
cd tools/crash_staging
flutter pub get --offline --enforce-lockfile
flutter analyze --no-pub
flutter test --no-pub -r expanded
```

Analisis statis bersih dan tujuh tes lulus. [Tes](../../tools/crash_staging/test/crash_staging_test.dart) menjalankan plugin Dart sampai pesan Pigeon dengan host Firebase sintetis. Pengujian mencakup ketiadaan persetujuan, lingkungan dan endpoint keliru, Android di luar target, staging USB, paket dan versi berbeda, pasangan proyek dan aplikasi Firebase yang keliru, serta kegagalan pembersihan. Kedua jalur error Flutter dan platform menguji kategori, modul, UUID, frame sintetis, penanda fatal, penolakan pemasangan ganda, urutan permintaan penghapusan dan pelepasan handler. Host hanya menerima penonaktifan koleksi, permintaan penghapusan dan pencatatan tersaring pada dua jalur berhasil.

## Syarat sebelum membuat build QA terhubung

1. Selesaikan tinjauan [ADR 0037](../../docs/adr/0037-diagnostik-mobile.md) dan tiket 29. Periksa data otomatis native, ID instalasi, metadata build dan loading units yang dapat ditambahkan plugin, crash native, ANR, retensi, akses dan penghapusan. Pertahankan isolasi build sampai disetujui.
2. Pada target QA tersendiri, verifikasi manifest gabungan dan status koleksi sejak sebelum proses Android dimulai. Pemasangan handler Dart tidak dapat membatasi perilaku otomatis SDK saat startup. Gunakan proyek staging terpisah dan verifikasi tanda tangan serta hash artefak di proses rilis.
3. Setelah disetujui, integrator menyediakan Firebase staging yang telah diinisialisasi dengan koleksi mati. Panggil `attachStagingCrashlytics` dengan konfigurasi yang sama dengan aplikasi dan `ReviewedTarget` dari catatan persetujuan independen. Jangan membuat persetujuan dari nilai runtime atau konfigurasi jarak jauh. Pencocokan URL HTTPS, ID aplikasi Android staging, nomor build, proyek dan ID aplikasi Firebase hanya memeriksa kesesuaian target. Hasil null berarti integrasi tidak terpasang. Simpan callback hasil sukses dan tunggu pemanggilannya saat pencabutan. Jangan memasang reporter kedua di startup.
4. Uji terpisah penyimpanan, penghapusan lokal, lalu lintas sejak startup, simbol, ANR dan penerimaan laporan sintetis setelah izin tersedia. [Batas uji dan simbol sebelumnya](crash-wave12.md) tetap berlaku. Belum ada bukti pengiriman, penghapusan native, sesi bebas crash atau kesiapan produksi.
