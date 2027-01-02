# Empat jalur optimasi kapasitas

Rilis ditahan. P95 baca tetap melampaui satu detik. Perubahan tersedia di checkout lokal. Belum ada perubahan pada server.

## Pengujian HTTP

Perbandingan di host bersama dengan database PostGIS sementara. Revisi awal 86b6f0a memakai berkas uji HTTP yang sama dari workspace, satu proses per host dan pool lama. Kandidat memakai perintah `bash scripts/test-isolated.sh --cluster-1000`, empat proses Uvicorn lokal yang mendapat beban merata dan pool 8+0 tiap proses. Masing-masing konfigurasi diuji berurutan sesudah pemanasan 20 dan 100 permintaan. Tiap putaran mengirim 700 permintaan riwayat pribadi, 200 dashboard dan 100 portal menggunakan identitas sintetis berbeda.

| Profil | Putaran | HTTP 200 | p50 detik | p95 detik | p99 detik | Respons per detik | CPU detik PostgreSQL |
|---|---|---:|---:|---:|---:|---:|---:|
| Awal | 1 | 1.000 | 11,62 | 14,52 | 14,97 | 65,80 | 18,30 |
| Awal | 2 | 1.000 | 17,77 | 21,95 | 22,35 | 44,50 | 19,97 |
| Kandidat | 1 | 1.000 | 6,44 | 9,40 | 9,64 | 102,76 | 12,99 |
| Kandidat | 2 | 1.000 | 3,03 | 4,83 | 4,97 | 199,37 | 7,50 |

Semua proses kandidat mencapai 250 permintaan aktif. P95 dari masuk API hingga koneksi pertama sekitar 8,70–9,44 detik pada putaran pertama dan 4,30–4,64 detik pada putaran kedua. Nilai ini mencakup penjadwalan, pemeriksaan koneksi dan pekerjaan aplikasi sebelum SQL. Waktu tersebut dapat menyebabkan kegagalan probe LB ketika pool jenuh. Pengukuran bukan uji CLB atau Caddy. Jangan menonaktifkan probe untuk mengatasi kejenuhan.

P95 per rute kandidat pada putaran pertama dan kedua berturut-turut adalah 9,27 dan 4,79 detik untuk riwayat, 9,57 dan 4,97 detik untuk dashboard serta 9,43 dan 4,85 detik untuk portal. Variasi host dan cache cukup besar. Dua putaran tidak membuktikan besaran peningkatan di produksi atau kontribusi masing-masing perubahan. [Pengujian terdahulu](w7-1000-http.md) juga memperlihatkan variasi antarsesi.

## Pemeriksaan lain

- [Pool PostgreSQL](w8-pool.md), [pengambilalihan tugas](w8-multi.md) dan [kueri riwayat](w8-postgresql.md). Tujuh pengujian SQL dan isolasi akses lulus setelah perubahan terakhir.
- Redis memakai antrean koneksi dengan batas tunggu satu detik serta pool terpisah untuk pemeliharaan. Permintaan yang datang saat GET heartbeat masih berjalan berbagi operasi baca yang sama. Setiap pemanggil memeriksa tanda tangan dan waktu. Hasil yang selesai tidak disimpan sebagai cache. Uji pembatalan satu pemanggil tetap menyelesaikan 999 pemanggil lain.
- `bash scripts/test-isolated.sh --redis-burst` lulus 10 pengujian. Sebanyak 1.000 upaya pada kunci yang sama menghasilkan 700 izin dan 300 penolakan 429 sesuai batas. Penghitung akhir, TTL dan ping pada pool pemeliharaan diperiksa. Tidak ada 503 pada simulasi ini.
- Uji HTTP mematikan lifespan, menggunakan koneksi loopback yang dibuka sebelumnya, melewati login aktual dan tidak melibatkan Redis, biometrik, penulisan absensi atau replay WAL. Uji tugas berkala dan Redis terpisah. Sebelum keputusan kapasitas, ulangi [pengujian](../../../docs/PERFORMANCE_TESTING.md) di dua mesin native dan generator terpisah. Pantau koneksi, antrean, p95, pembagian proses, status heartbeat dan probe selama beban baca dan tulis.
