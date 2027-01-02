# Gelombang 18 · Batas data diagnostik QA

[Tiket 11](issues/11-diagnostik.md) masih parsial. [Paket QA](../../tools/crash_staging/lib/crash_staging.dart) tetap terpisah dari aplikasi karyawan. Tidak ada pengaktifan Firebase native, akses akun, pengiriman vendor, perubahan API atau migrasi.

## Perubahan

[Pemeriksa sebelum SDK](../../tools/crash_staging/lib/src/checked_recorder.dart) memakai daftar jenis kesalahan dan modul yang ditinjau tersendiri. Jika aplikasi kelak memperluas daftar, adapter tetap menolak nilai baru sampai ditinjau. Hanya satu ID korelasi berbentuk UUID v4 dan satu frame statis yang sesuai dengan modul yang diterima. Pencetakan detail ditolak. SDK menerima daftar yang tidak dapat diubah serta frame yang dibentuk ulang. Penolakan memicu alur penghentian dan permintaan pembersihan yang sama dengan kegagalan penulisan pada [gelombang 16](crash-wave16.md).

## Verifikasi lokal

Jalankan `bash scripts/mobile-regression.sh crash` dari akar proyek dengan dependensi tersimpan di cache. Analisis Flutter bersih dan 23 tes lulus. [Sebelas tes batas data](../../tools/crash_staging/test/checked_recorder_test.dart) mencakup sepuluh masukan ditolak sebelum memanggil SDK dan satu kasus salinan data yang terpisah. Kasus negatif mencakup teks kesalahan mentah, modul baru, frame tambahan atau kosong, modul berbeda, informasi tambahan, ID hilang atau tidak sesuai dan pencetakan detail. [Dua belas tes adapter](../../tools/crash_staging/test/crash_staging_test.dart) tetap lulus dengan plugin Dart dan host Pigeon sintetis, termasuk laporan fatal dan nonfatal.

Format ID hanya menguji bentuk, bukan asal atau keacakan. Penghasil di aplikasi tetap membuat UUID baru untuk setiap laporan. Pemeriksaan ini tidak mencakup metadata otomatis native, ANR, simbol, retensi, penghapusan di penyedia atau perhitungan sesi bebas crash. Pertahankan status nonaktif sampai [peninjauan privasi](../../docs/adr/0037-diagnostik-mobile.md) dan persetujuan target QA independen.
