# Gelombang 9 · SQL riwayat dan lingkup izin

Untuk satu halaman riwayat terisi tanpa roster, batas setelah autentikasi turun dari empat perintah SQL menjadi tiga. Pengukuran ini mengecualikan sesi dan audit. Riwayat pribadi menyumbang 70% permintaan dalam simulasi.

1. Peran dan penempatan dibaca ulang melalui UNION ALL setiap permintaan, dengan ID pengguna dan organisasi sebagai parameter. Pemeriksaan sesi dan kebijakan akses tetap berlaku.
2. Kueri halaman, urutan dan hitungan tetap sama. Halaman kosong setelah halaman pertama masih memerlukan hitungan terpisah.
3. Kueri detail mengambil kode pengecualian melalui subkueri agregat berkorelasi. Predikat yang sama digunakan saat meninjau absensi. Kode wajib cocok dengan organisasi dan pegawai. Sinyal lokasi tanpa ID catatan juga wajib terbuka serta cocok dengan kantor dan tugas. Dua pencarian LATERAL untuk percobaan geofence dan keputusan terakhir tetap dibatasi satu baris. Identitas organisasi, pegawai, kantor dan shift diperiksa lagi sebelum memasang detail. Roster masih memerlukan kueri tambahan bila ada penugasan.

Setiap proses menyimpan dua struktur pernyataan SQLAlchemy. ID dan hasil kueri tidak disimpan. Konstruktor detail dan izin masing-masing memerlukan sekitar 504 dan 79 mikrodetik pada pengukuran lokal menggunakan timeit dengan 100 panggilan, minimum dari tiga putaran. Pengambilan struktur yang sudah dibangun sekitar 0,02 mikrodetik per panggilan. Ini hanya mengukur konstruksi objek Python sebelum eksekusi SQL. Dampak terhadap P95 harus diukur melalui HTTP.

Kedua pernyataan berhasil dikompilasi dengan dialek PostgreSQL asyncpg. Ruff untuk nama dan impor lulus. Pengujian terisolasi di `tests/test_capacity_sql.py` membatasi jumlah perintah serta memeriksa keputusan terbaru, pengecualian langsung, sinyal sebelum absensi, pemisahan organisasi, tanggal dan total halaman kosong. Tidak ada migrasi atau indeks baru. Pada staging dengan data representatif, periksa `EXPLAIN (ANALYZE, BUFFERS)` khususnya jumlah baris pengecualian yang dibaca per catatan ketika riwayat pegawai panjang. Belum ada bukti rencana eksekusi dari staging.
