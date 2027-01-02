# Tiket 11 · Identitas build staging dan pencabutan selama penulisan

**Status parsial.** [Adapter staging](../../tools/crash_staging/lib/crash_staging.dart) tetap terpisah dari paket karyawan. Tidak ada inisialisasi Firebase native, perubahan manifest, pengaktifan koleksi atau pengiriman laporan. [Batas pengujian gelombang 15](crash-wave15.md) tetap berlaku.

## Perubahan untuk integrator QA

`ReviewedTarget` kini juga membutuhkan `version` dan `certificateSha256`. Ambil versi dan nomor build dari pasangan yang ditinjau. Gunakan sidik sertifikat staging dari catatan persetujuan rilis independen dalam 64 digit heksadesimal huruf kecil. Jangan membentuk persetujuan dari metadata aplikasi yang sedang dijalankan. Adapter mencocokkan versi tiga bagian, nomor build positif hingga 2.100.000.000, nama paket dan sidik SHA-256 dari PackageInfo sebelum mengakses Firebase. Konfigurasi staging yang menyertakan header khusus ditolak.

Pemeriksaan di perangkat ini hanya tambahan. Pada Android modern package_info_plus 10.2.2 dapat mengembalikan sertifikat pertama dalam riwayat rotasi atau salah satu dari beberapa penanda tangan. Identitas berkas APK dan sertifikat aktif masih memerlukan [verifikasi pasangan rilis](../../mobile/scripts/release_pair.py) secara independen. Bila sidik tidak cocok, biarkan pelaporan mati dan periksa riwayat penandatanganan.

## Pengujian lokal

Jalankan `bash scripts/mobile-regression.sh crash` dari akar proyek dengan dependensi di cache. Analisis statis bersih. Seluruh 12 [tes](../../tools/crash_staging/test/crash_staging_test.dart) lulus dengan plugin Dart serta host Pigeon sintetis. Lima kasus tambahan mencakup versi dan sertifikat salah, persetujuan rusak yang kebetulan sama dengan paket, header khusus, kegagalan penulisan dan pencabutan sebelum penulisan selesai.

Pada dua kasus terakhir hanya satu permintaan catat yang mencapai host. Laporan kedua yang menunggu dibatalkan, handler lama dipulihkan dan pembersihan diminta. Penyelesaian terlambat sesudah pencabutan memicu pembersihan ulang. Hasil ini membuktikan urutan panggilan, tanpa membuktikan penghapusan oleh SDK native.

Aktivasi tetap menunggu [peninjauan privasi](../../docs/adr/0037-diagnostik-mobile.md) dan persetujuan target QA. Data otomatis native, ANR, simbol, penghapusan, penerimaan vendor dan jumlah sesi bebas crash masih belum diverifikasi.
