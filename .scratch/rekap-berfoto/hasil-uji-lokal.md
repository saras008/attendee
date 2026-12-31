# Uji lokal rekap berfoto dan absensi

## Lingkungan

- Docker Compose lokal dengan migrasi 0090_photo_exports, portal pada port 3000, API pada port 8000 dan worker terpisah. Konfigurasi QR lokal memakai alamat loopback. Produksi tetap memerlukan HTTPS.
- [Pengujian R2](r2_check.py) memakai FastAPI TestClient, PostgreSQL/PostGIS 16 sementara, data sintetis, dan proses Python terpisah untuk worker. Koneksi ke basis data pengembangan hanya membaca profil penyimpanan melalui transaksi read-only. Pengujian tidak memakai akun karyawan maupun foto operasional.
- R2 sungguhan menangani unggah bukti absensi, pembuatan dan pembacaan thumbnail, penulisan ZIP, unduhan dan pembersihan. Setiap ekspor memakai satu pasangan foto uji yang dirujuk berulang dengan ID bukti berbeda. Ini menguji permintaan dan transfer, tetapi belum mewakili variasi 1.000 objek berbeda.
- Uji FINAL terpisah mencakup pemeriksaan, persetujuan oleh akun kedua, penguncian, pembacaan status QR, autentikasi ulang akun web sintetis, penolakan penggunaan ulang izin, unduhan ZIP dan pemeriksaan dua PDF. Pengujian ini menggunakan API dan autentikator uji. Belum ada pengujian manual dengan perangkat klien.

## Cara membaca hasil

Tiap putaran mencakup tiga skenario berurutan. Dua pemanggil menjalankan 20 pasang masuk dan pulang per skenario. Setiap sampel mencakup pembuatan sesi dan pengiriman satu absensi beserta swafoto. Login dilakukan di luar pengukuran. P95 merupakan waktu sampel ke-38 dari 40 sampel terurut. Aplikasi dinyatakan menerima transaksi bila respons sukses dan status tidak ditolak. Jumlah foto yang tersimpan juga diperiksa.

Satu pekerjaan mencakup 500 personel dengan satu penugasan per orang dalam periode mingguan, sehingga memuat 1.000 pembacaan thumbnail dan menghasilkan 20 PDF detail ditambah satu ringkasan. Dua pekerjaan berjalan untuk dua organisasi berbeda. Pemrosesan masih berlangsung saat sampel terakhir selesai. Durasi ekspor merupakan waktu sampai semua pekerjaan selesai, termasuk startup proses dan unggahan, tanpa waktu unduh. Angka tidak mewakili laporan 26 hari untuk 500 personel.

Putaran awal memakai lima pembacaan per pekerjaan dan JPEG sintetis yang menghasilkan ZIP sekitar 86,7 MB. API saat itu melakukan operasi penyimpanan sinkron dan memeriksa bucket setiap kali mengunggah. Putaran berikutnya memakai koneksi R2 berulang, unggahan di thread terpisah, serta penyesuaian dimensi thumbnail yang menghasilkan ZIP sekitar 43 MB. Perubahan ukuran data dan kondisi jaringan turut memengaruhi hasil. Pada putaran awal pembangunan ulang image lokal turut berjalan setelah sampel absensi terakhir selesai.

## Pengukuran

| Putaran | Ekspor serentak | Median (ms) | P95 (ms) | Maksimum (ms) | Gagal | Ekspor selesai (detik) |
|---|---:|---:|---:|---:|---:|---:|
| Awal, 5 baca | 0 | 1403.2 | 1959.4 | 2441.1 | 0/40 | — |
| Awal, 5 baca | 1 | 1531.3 | 2294.9 | 2819.6 | 0/40 | 63.32 |
| Awal, 5 baca | 2 | 1559.3 | 1947.5 | 2070.7 | 0/40 | 107.96 |
| Optimasi, 5 baca | 0 | 649.5 | 875.6 | 1153.7 | 0/40 | — |
| Optimasi, 5 baca | 1 | 814.5 | 1163.0 | 1376.6 | 0/40 | 41.97 |
| Optimasi, 5 baca | 2 | 733.6 | 1060.4 | 1309.2 | 0/40 | 64.79 |
| Optimasi, 2 baca | 0 | 649.8 | 1267.6 | 1919.6 | 0/40 | — |
| Optimasi, 2 baca | 1 | 639.8 | 822.2 | 1044.1 | 0/40 | 73.31 |
| Optimasi, 2 baca | 2 | 663.5 | 1049.3 | 1413.3 | 0/40 | 90.11 |

[Data latensi per transaksi](latensi.json) mencakup 360 transaksi terukur. Tidak ada permintaan absensi yang gagal, tetapi sampel terbatas dan jaringan turut memengaruhi P95. Semua 9 ZIP uji beban dapat diunduh dan didekripsi, dengan 21 PDF per ZIP. Objek sintetis dan berkas hasil uji dibersihkan setelah setiap putaran.

## Keputusan lokal

Worker memakai dua pekerjaan global, satu pekerjaan per organisasi dan dua pembacaan foto paralel per pekerjaan. Dengan dua ekspor, median absensi naik 13,7 ms (2,1%) dari baseline putaran yang sama. P95 turun pada sampel itu, tetapi variasi antarputaran cukup besar sehingga tidak dapat disimpulkan bahwa ekspor mempercepat absensi. Konsekuensi pembatasan adalah waktu penyelesaian dua ekspor naik dari 64,79 menjadi 90,11 detik.

Hasil hanya berlaku pada dua pemanggil dan profil jaringan saat pengukuran. Uji ini belum memvalidasi jam pergantian shift dengan banyak ponsel, deteksi wajah, 26.000 objek berbeda per pekerjaan, atau penghapusan otomatis setelah 61 hari. Sebelum produksi, lakukan pengukuran dengan rasio permintaan puncak dan jumlah bukti aktual di lingkungan staging.
