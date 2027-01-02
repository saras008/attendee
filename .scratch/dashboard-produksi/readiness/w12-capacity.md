# Gelombang 12 · Verifikasi staging dan simulasi native

**Tahan rilis.** Belum ada dua host staging yang teridentifikasi untuk proyek ini, URL, sesi uji web atau jendela penghentian host. Hasil berikut berasal dari satu Mac dengan beban lain, Docker dua vCPU dan pembangkit beban pada mesin yang sama. Tidak ada deploy atau penghentian layanan pengguna.

## API dengan HAProxy 3.5.2 lokal

PostgreSQL 16.16 ARM64 terverifikasi saat proses berjalan. Dua kelompok Uvicorn berbagi satu PostgreSQL dan Redis sementara. Uji GET menggunakan akun sintetis dengan komposisi riwayat pribadi 70%, dashboard 20%, dan portal 10%. TLS dan sambungan HTTP dipanaskan sebelum pengukuran. Setelah mengukur kedua kelompok, peluncur menghentikan B, menunggu HAProxy mendeteksi perubahan lalu mengulang dua lonjakan pada A. [CSV](w12-results.csv) memuat hasil per rute.

| Worker per kelompok | Kedua kelompok, p95 detik | A saja, p95 detik | Peralihan teramati |
|---|---:|---:|---:|
| 2 | 3,73 / 3,37 | 3,62 / 2,76 | 2,03 detik |
| 3 | 3,32 / 10,22 | 8,63 / 4,35 | 1,86 detik |

Profil native dan native6 mencatat 14.400 respons HTTP 200 terukur. Semua delapan lonjakan 1.000 mencapai overlap penuh, terbagi 500/500 atau 1.000/0. Seluruhnya gagal ambang satu detik. Pada tiga putaran 750, tidak semua permintaan aktif bersamaan. P95 tercepat saat kedua kelompok aktif memiliki antrean p95 tertinggi antarworker 3,02 detik. Durasi peralihan dikecualikan dari p95 permintaan. Percobaan ini tidak mengukur permintaan yang sedang berjalan ketika B berhenti.

## Kegagalan yang tidak termasuk dalam angka sambungan aktif

- TCP dan bridge menggunakan HAProxy dalam Docker menuju Uvicorn di host. Koneksi direset saat membuka tingkat 500 dan 1.000. Pada bridge ada 375 galat dalam 1.600 permintaan terukur sebelum berhenti. CSV memuat tingkat yang selesai saja.
- Cold memakai HAProxy di host, sambungan TLS klien terbuka dan sambungan HTTP backend baru. Sebanyak 1.547 dari 7.200 permintaan menghasilkan 502 atau 503. Batas backlog mesin lokal 128. Penyebab belum terisolasi. Kolom observed pada gelombang tanpa overlap tidak dapat membuktikan distribusi aktual karena worker dapat mengosongkan penghitung saat tidak aktif.
- Jalur staging sebenarnya melalui web Next.js belum diuji. [Uji konfigurasi HAProxy 3.2](w12-haproxy.md) menggunakan web sintetis dan mengukur kondisi peralihan secara terpisah.

## Verifikasi lainnya

[Promosi database](w12-failover.md) lulus secara lokal, termasuk pengulangan native. Penanda tersedia sesudah perpindahan dan penulis baru berhasil menerima perubahan pada 9,4 detik. Bukti ini tidak menjamin ketersediaan API. [Pemeriksaan dua host](w12-postgresql.md) dan [peluncur staging](../../../docs/PERFORMANCE_TESTING.md) siap untuk lingkungan yang ditunjuk. Sebanyak 16 tes offline dan dua tes TLS lokal lulus. Validasi akhir memerlukan telemetri kedua host, trafik saat peralihan, dan pengujian klien baru serta sambungan aktif. Pertahankan tiket 105 dan 106 terbuka.
