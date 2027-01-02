# Gelombang 9 · Benchmark API bertingkat

**Tahan rilis untuk target 1.000 serentak.** Tidak ada profil yang mencapai p95 ≤1 detik di setiap rute selama dua putaran. Seluruh 15.600 permintaan terukur pada tiga profil kandidat berhasil dengan overlap penuh. Konfigurasi awal mengalami 1.283 respons HTTP 503 di putaran pertama, masing-masing 174, 529 dan 580 saat beban mencapai 500, 750 dan 1.000. Persentil hanya untuk respons sukses.

## P95 gabungan dalam detik

Setiap sel memuat putaran pertama / kedua. [CSV per rute dan pemakaian CPU](w9-results.csv) mengecualikan pemanasan. [Cara mengulang](../../../docs/PERFORMANCE_TESTING.md).

| Serentak | Awal | SQL baru langsung | Ping adaptif 500 ms | PgBouncer 16 |
|---:|---:|---:|---:|---:|
| 100 | 4,64 / 17,33 | 5,18 / 1,28 | 1,75 / 1,30 | 1,49 / 0,95 |
| 250 | 13,98 / 18,96 | 4,04 / 2,69 | 5,30 / 3,63 | 2,39 / 2,04 |
| 500 | 56,24 / 9,99 | 7,48 / 8,52 | 6,96 / 6,76 | 3,42 / 4,16 |
| 750 | 34,30 / 12,37 | 7,21 / 21,41 | 12,42 / 10,09 | 4,72 / 7,00 |
| 1.000 | 33,41 / 28,26 | 7,30 / 21,64 | 9,74 / 9,39 | 7,82 / 9,93 |

Pada 100 permintaan melalui PgBouncer di putaran kedua, p95 gabungan 954,8 ms tetapi dashboard 1.007,7 ms. Pada 1.000 permintaan p95 tertinggi antarproses hingga memperoleh koneksi pertama sudah 7,01–21,17 detik di tiga profil kandidat. Angka tersebut mencakup penjadwalan dan pemeriksaan sebelum checkout. Empat proses API menghabiskan 7,42–9,10 detik CPU total per lonjakan 1.000, kontainer PostgreSQL 5,65–8,53 detik CPU. CPU proxy terpisah tidak tercakup. Menambah koneksi saja belum terbukti memadai.

## Batas bukti dan keputusan

Empat proses Uvicorn pada satu Mac berbagi host dengan pembangkit beban dan Docker. PostGIS memakai emulasi amd64 pada ARM. Beban lain di host berubah antarputaran, termasuk pengujian lain saat pengukuran awal. Snapshot awal dan kandidat juga memuat perbedaan lain yang sedang dikembangkan. Ketiga profil kandidat memakai satu snapshot identik. Selisih kinerja awal dan kandidat tidak dapat diatribusikan hanya ke SQL. Simulasi 70% riwayat pribadi, 20% dashboard super_admin dan 10% portal memakai data sintetis serta koneksi TCP yang sudah terbuka. Redis, TLS, load balancer, penulisan dan failover dua host belum diuji di sini.

Pertahankan koneksi langsung dan ping penuh sebagai bawaan. [SQL](w9-sql.md) mengurangi perintah riwayat. [Ping adaptif](w9-pool.md) tetap opsional. [PgBouncer](w9-pgbouncer.md) hanya untuk eksperimen. Uji RLS dua organisasi melalui satu backend berhasil selama delapan transaksi. Uji HTTP menggunakan pengguna database fixture yang memiliki hak tinggi sehingga tidak membuktikan RLS produksi.

Langkah berikutnya adalah memisahkan waktu antre pool dari waktu eksekusi SQL, memeriksa rencana kueri dashboard dengan data representatif dan mengulang di staging dengan generator terpisah. Ukur kondisi dua host aktif serta satu host tersisa sebelum menetapkan spesifikasi server.

Verifikasi lokal lulus untuk 34 tes konfigurasi Compose dan pool serta tujuh tes PostGIS terisolasi terkait SQL, akses dashboard, absensi dan portal.
