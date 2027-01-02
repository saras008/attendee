# Tiket 11 · Persiapan pelaporan crash Android

**Status parsial.** [ADR 0037](../../docs/adr/0037-diagnostik-mobile.md) dan [tiket 29](verification-29.md) mensyaratkan pemeriksaan privasi sebelum SDK vendor diaktifkan. Aplikasi bawaan tidak memuat Firebase, tidak memiliki jalur pengiriman laporan dan tidak membuka endpoint. Tidak ada pemakaian kredensial atau unggahan simbol.

## Pengamanan lokal

[Startup](../../mobile/lib/main.dart) menerima [adapter staging](../../mobile/lib/core/error/staging_reporter.dart) opsional. Hanya satu adapter dapat terpasang setelah tinjauan eksplisit di lingkungan staging. Callback mengatur koleksi otomatis ke false, memeriksa ulang status dan meminta penghapusan laporan lama sebelum memasang handler. Jika awalnya aktif atau status berubah saat melaporkan, sesi dihentikan. Kesalahan redaksi dan kegagalan transport juga melepaskan handler serta memicu pembersihan. Pencabutan oleh integrator memakai `await reporter.stop()`. Laporan yang menunggu dibatalkan dan penyelesaian penulisan yang terlambat memicu penghapusan ulang.

Batas tunggu lokal tiga detik per panggilan asinkron merupakan pilihan implementasi. Timeout tidak dapat membatalkan operasi native. Upaya pembersihan lokal tidak menjamin penghapusan oleh SDK. [Filter Dart](../../mobile/lib/core/error/crash_diagnostics.dart) tetap hanya mengirim kategori, modul, UUID acak, penanda fatal dan frame sintetis ke callback uji. Sinyal ini tidak mengukur jumlah sesi bebas crash.

## Verifikasi yang dapat diulang

Seluruh 322 tes Flutter lulus termasuk 23 tes error dan tujuh [tes adapter](../../mobile/test/core/error/staging_reporter_test.dart). Flutter analyze tanpa temuan. Dari direktori mobile jalankan perintah berikut. Untuk kandidat nyata, gunakan sidik jari sertifikat staging dari sumber rilis independen.

```sh
flutter test --no-pub test/core/error -r expanded
flutter analyze --no-pub
flutter test --no-pub -r expanded
python3 -m unittest discover -s scripts -p 'test_crash_symbols.py'
python3 scripts/check_crash_symbols.py "$CANDIDATE_DIR" \
  --certificate-sha256 "$STAGING_CERT_SHA256" --readelf "$NDK_LLVM_READELF"
```

[Pemeriksa simbol](../../mobile/scripts/check_crash_symbols.py) memeriksa ulang tanda tangan, hash, versi dan metadata koleksi pada pasangan rilis. Setiap ABI wajib mempunyai pustaka libapp.so identik di APK dan AAB, ID build ELF yang sesuai dengan libapp.so.sym dan tabel simbol. [Dua tes Python](../../mobile/scripts/test_crash_symbols.py) lulus. Simulasi menggunakan pasangan sintetis gelombang 11 versi 1.0.0+7001 dan pin dari manifest lokal. Ketiga ABI arm64-v8a, armeabi-v7a dan x86_64 cocok. Build ini mendahului adapter baru. Pin simulasi hanya memeriksa konsistensi lokal. Hasil ini belum menilai simbol Dart terpisah, pemetaan R8 atau kemampuan vendor memulihkan baris sumber.

## Setelah persetujuan

1. Isolasi SDK di target staging khusus, kunci versi dan periksa pengumpulan otomatis native sebelum inisialisasi. Persetujuan tidak boleh bersumber dari pengaturan pengguna aplikasi.
2. Hubungkan pembacaan status koleksi otomatis, setter, penghapusan laporan tertunda dan recordError ke adapter. Pertahankan mekanisme pengiriman terpisah hingga ada persetujuan atas seluruh muatan. Uji pencabutan saat luring dan setelah restart. Tolak kandidat bila pembersihan gagal.
3. Ikuti [matriks staging](verification-11.md) untuk uji sesi normal, Flutter, platform, native dan ANR. Verifikasi simbol dan laporan di penyedia. Gunakan agregat sesi terverifikasi untuk 32.

## Pasangan akhir gelombang 12

Pasangan sintetis 1.0.0+7001 pada `dist/mobile/ticket-01-synthetic-18buws1e/verified` memuat adapter terbaru. SHA-256 seluruh 313 berkas masukan sesuai sesudah build ulang. Pemeriksaan pasangan dan ketiga ABI lulus. Arsip simulation.zip lulus pemeriksaan integritas. Pin berasal dari manifest sintetis untuk pencocokan lokal. URL dan kunci sementara hanya untuk uji build. Jangan gunakan untuk login, UAT resmi atau distribusi.
