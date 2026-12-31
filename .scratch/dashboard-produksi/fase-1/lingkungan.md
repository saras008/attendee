# Tiket 88 · Isolasi lingkungan

[Runbook](../../../docs/dashboard-staging.md) · [Compose dashboard](../../../docker-compose.dashboard-staging.yml) · [Pelacak](../implementation-progress.md) · [Tiket](../issues/88-env.md)

## Temuan awal dan kontrol

Sebelumnya fixture menjalankan ekstensi, drop_all dan create_all langsung pada URL yang diberikan. Peninjauan statis menunjukkan Compose utama juga menentukan nama volume PostgreSQL tetap. Pengujian negatif memakai objek tiruan. Tidak ada percobaan menjalankan fixture pada database pengembangan, staging bersama atau produksi.

| Lingkungan | Pemisahan | Bukti |
|---|---|---|
| Tes lokal | Container baru dengan tmpfs, port loopback acak, konfigurasi sintetis, tanpa berkas lingkungan proyek | [Runner](../../../scripts/test-isolated.sh) |
| CI | Database service job dengan komentar acak baru sebelum migrasi | [Workflow](../../../.github/workflows/ci.yml) |
| Staging dashboard | Proyek attendance-dashboard-staging, database attendance_staging, cache internal, volume bukti lokal, origin khusus dan jalur BFF privat | [Pemeriksa model](../../../scripts/check-staging.py) |
| Produksi, dev dan staging lain | Dikecualikan dari fixture otomatis. Nama proyek dan kredensial staging web terpisah. | [Pemeriksaan sebelum DDL](../../../tests/disposable.py) |

Dua belas kasus negatif memeriksa lingkungan, target, port, pengalihan host, penanda kosong, database salah dan identitas server berbeda. Pengecualian menggunakan pesan tetap. Pemeriksaan nama aktual dan komentar terjadi di transaksi yang sama sebelum ekstensi atau perubahan tabel. Pemilik server yang sengaja meniru identitas tes tetap berada di luar perlindungan ini. Jangan menggunakan ulang kredensial atau penanda.

## Latihan lokal 31 Desember 2026

API ASGI lokal memakai konfigurasi ketat setara produksi dengan kredensial sintetis. PostGIS 16-3.5 dan Redis 7.4 berjalan dalam dua container sementara baru. Operator otomatis memeriksa nama database dan kesiapan TCP lebih dahulu. Migrasi dari kosong mencapai 0091_photo_backups dan bootstrap berhasil. Tidak ada fixture destruktif di database latihan. Hanya container latihan yang dijeda, satu per satu, lalu diaktifkan kembali.

| Dependensi dijeda | Readiness | Liveness | Waktu pemeriksaan gagal dan live | Setelah pulih |
|---|---|---|---|---|
| PostgreSQL | 503 | 200 | 4,01 detik | 200 |
| Redis | 503 | 200 | 2,01 detik | 200 |

Log lokal mencatat dua transisi WARNING readiness degraded dan dua INFO readiness recovered. Badan respons publik hanya berisi status. Uji pengulangan gangguan memverifikasi deduplikasi per proses dan ketiadaan nilai pengecualian sintetis dalam log. Waktu di atas merupakan satu pengamatan per dependensi. Pembatalan koneksi PostgreSQL dapat memerlukan waktu tambahan setelah batas pemeriksaan dua detik.

Pemeriksaan render Compose lulus. Pengujian integrasi menggunakan proses API lokal dan dua dependensi nyata. Build lengkap kedua image staging, DNS, reverse proxy TLS, login passkey staging dan pengiriman peringatan ke petugas belum diuji. Tidak ada deployment, pemberitahuan eksternal atau perubahan skema baru. Jika readiness gagal, tahan promosi, pulihkan dependensi terisolasi, verifikasi 200 dan tinjau log. Jangan arahkan web staging ke API produksi.

Pemeriksa konfigurasi juga diuji dengan tujuh perubahan pada hasil render sintetis. Tujuan BFF salah, origin berbeda, cookie tidak aman, kunci BFF tidak cocok, target database asing, backend penyimpanan S3 dan Redis asing semuanya ditolak. Pembuatan ulang berkas kredensial yang sudah ada gagal sesuai harapan. Gunakan [generator](../../../scripts/staging-config.py) dan [pemeriksa](../../../scripts/check-staging.py) dengan akun khusus. Pengujian perubahan render ini dilakukan sekali secara lokal. CI memeriksa hasil render normal.
