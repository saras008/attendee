# Latihan rollback API dan kompatibilitas antrean

31 Desember 2026 · Codex · API kandidat berbasis 0bab090 dengan perubahan lokal, API sebelumnya dari arsip Git 0bab090eacd40dbc9cbf2b33e1fbea9500cbf09c, mobile berbasis 26d28ea. Revisi Git ini merupakan pembanding lokal. Belum ada konfirmasi bahwa revisi tersebut mewakili versi produksi yang didukung.

## Pengulangan

Jalankan dari akar proyek dengan Docker lokal, citra PostGIS 16-3.5 dan lingkungan Python proyek. Peluncur membuat kontainer sementara dengan penanda unik, memeriksa target dan menjalankan aplikasi di direktori sementara. Perlu riwayat Git yang memuat revisi pembanding.

```sh
python3 scripts/check-staging.py
python3 scripts/check-mobile-staging.py
scripts/test-isolated.sh --rollback-drill
scripts/test-isolated.sh tests/test_guard_routes.py -k sos
(cd mobile && flutter test --no-pub test/core/sync/operation_sync_queue_test.dart)
```

## Hasil lokal

Pemeriksaan isolasi staging web dan mobile lulus. [Latihan API](../../scripts/rollback_drill.py) memigrasikan PostGIS kosong sampai 0106_emergency_policy dan menjalankan tiga tahap tanpa menurunkan skema. Dua bentuk permintaan SOS per tahap memakai kolom minimal dan kolom opsional eksplisit, melalui TestClient dan login sintetis. Setiap tahap mengirim ulang semua transaksi terdahulu dan mengulang kiriman baru. Hasil dihitung dari ID respons.

| Tahap | ID unik kumulatif | Hasil |
|---|---:|---|
| Kandidat | 2 | Ulang identik mengembalikan ID semula |
| API Git sebelumnya | 4 | Menerima dua kiriman baru dan membaca ulang dua kiriman kandidat |
| Kandidat kembali | 6 | Seluruh kiriman lama terbaca dan dua ID baru berbeda |

Percobaan pertama gagal pada tahap ketiga dengan HTTP 409 karena API lama tidak menyimpan digest permintaan. Setelah perbaikan, API kandidat membandingkan semua kolom SOS ketika digest tidak ada, setelah pemeriksaan organisasi, petugas dan lokasi. Digest yang ada tetap harus cocok. Perubahan isi dengan kunci sama ditolak 409 pada kandidat. API lama sendiri hanya membandingkan kunci dan tidak memiliki perlindungan penerimaan terbaru. **Jangan promosikan arsip pembanding ini sebagai rollback produksi.**

Lima tes antrean dan analisis terfokus lulus. [Kasus v1](../../mobile/test/core/sync/operation_sync_queue_test.dart) membuktikan ID, isi foto dan jumlah percobaan bertahan setelah transaksi milik akun baru dengan ID sama ditambah lalu dihapus. Bukti lama tanpa identitas pemilik tidak otomatis tampil atau dikirim. Rekonsiliasi kepemilikan masih diperlukan sebelum retensi berakhir.

## Batas dan keputusan

Tahan promosi. Uji ini belum mencakup instalasi dua APK yang ditandatangani kunci tetap, login staging, antrean nyata dari versi didukung, kompatibilitas semua rute absensi, replika penerimaan atau seluruh pipeline CI. Gunakan [T16](physical-checklist.md) pada staging. Periksa bukti dan ID sebelum dan sesudah pembaruan. Hentikan bila ada bukti hilang atau pengiriman ganda. Pertahankan antrean, jangan hapus data aplikasi. Hanya pulihkan API yang telah lulus pemeriksaan hak akses, stabilitas ID, penolakan konflik dan ketahanan tanda terima pada skema maju.

Regresi API SOS terisolasi lulus 3/3 dengan dua peringatan deprekasi, termasuk pengujian perubahan tujuh kolom dan digest tidak valid.

[Gelombang 14 · bukti dan batas verifikasi](regression-wave14.md)
