# Gelombang 13 — Batas koneksi API

Profil klaster standar mempertahankan maksimal 4 worker dan 32 koneksi per host termasuk overflow serta konfirmasi replikasi. Profil `CLUSTER_CAPACITY_PROFILE=32cpu128gb` mengizinkan 1–8 worker, melarang overflow, dan membatasi total per host secara terpisah hingga 32 koneksi HTTP dan 8 koneksi konfirmasi replikasi.

| Tahap | Worker per host | HTTP per worker | Konfirmasi per worker | Total pool API per host |
|---|---:|---:|---:|---:|
| Transisi | 2 | 4 | 1 | 10 |
| Target | 8 | 4 | 1 | 40 |

Pada target dua host, sediakan kapasitas untuk 80 koneksi API ditambah proses latar, migrasi, administrasi dan proses yang tumpang tindih saat restart. Periksa kapasitas PostgreSQL aktif sebelum menaikkan worker. Hanya profil besar menerima `CLUSTER_PGBOUNCER=1`. PgBouncer dapat mempertahankan hingga 32 koneksi HTTP ke PostgreSQL per host walau jumlah worker turun. Konfirmasi replikasi tetap langsung ke PostgreSQL. Tanpa flag, HTTP juga langsung.

47 pengujian lokal untuk batas pool, ping, liveness dan readiness lulus dengan dependensi simulasi. Ruff lulus. Hasil ini belum membuktikan P95 satu detik atau nol galat pada 1.000 pengguna serentak. Ukur waktu tunggu kedua pool dan kegagalan konfirmasi replikasi saat uji staging.
