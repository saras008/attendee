# Batas koneksi PostgreSQL pada dua server

## Anggaran per proses

| Variabel cluster | Bawaan | Rentang |
|---|---:|---:|
| DB_POOL_SIZE | 8 | 1–32 |
| DB_MAX_OVERFLOW | 0 | 0–10 |
| DB_POOL_TIMEOUT_SECONDS | 30 | 1–60 detik |
| DB_RECEIPT_POOL_SIZE | 2 | 1–8 |

SQLAlchemy membuka koneksi saat diperlukan. Setiap proses API mempertahankan maksimal DB_POOL_SIZE koneksi permintaan setelah dipakai. Overflow dapat menambah koneksi sementara. Konfirmasi penerimaan memakai pool tersendiri tanpa overflow dan tetap dibatasi lima detik termasuk penantian replay WAL. Kehabisan koneksi tidak mengesahkan penerimaan.

Anggaran API per host adalah API_WORKERS × (DB_POOL_SIZE + DB_MAX_OVERFLOW + DB_RECEIPT_POOL_SIZE). Preflight membatasi nilai ini sampai 32. Dua proses dengan nilai bawaan berarti 20 per host dan 40 untuk kedua host, seluruhnya menuju primary. Tiga proses antrean khusus masing-masing dibatasi satu koneksi. Cleanup, driver transfer dan monitor masing-masing dibatasi dua. Jumlah maksimum sembilan koneksi tersebut berada di luar anggaran API. Tambahkan kebutuhan pemeriksaan kesehatan terpisah, replikasi, migrasi, cadangan, alat operasi, pemulihan dan tumpang tindih saat restart. Verifikasi max_connections dan slot yang dicadangkan di PostgreSQL aktual sebelum mengubah ukuran pool.

Batas checkout tidak membatasi waktu eksekusi SQL. Timeout pool pada dependensi permintaan menghasilkan HTTP 503 dan Retry-After 1. Aplikasi tidak memutar ulang transaksi. Pertahankan ID idempoten untuk konfirmasi yang tertunda. Probe kesiapan bersaing dengan trafik API dan dapat mengembalikan 503 sebelum batas checkout tercapai. Uji perilaku LB saat jenuh di staging. Di luar cluster, batas lama 5 + 10 dan 4 untuk penerimaan dipertahankan kecuali ditetapkan secara eksplisit.

## Verifikasi

Sebanyak 31 uji offline lulus pada tests/test_pool_limits.py, tests/test_receipt_durability.py dan tests/test_cluster_application.py. Pemeriksaan mencakup penolakan ukuran tanpa batas, pengembalian koneksi setelah antrean penuh, respons 503, kegagalan konfirmasi, dan pelepasan kedua pool. Tidak ada akses ke database pengguna. Hasil waktu beban perlu dibandingkan pada perangkat dan profil permintaan yang sama.
