# Gelombang 10 · Kapasitas HTTP dan antrean koneksi

**Tahan rilis untuk 1.000 serentak.** Profil compact memenuhi syarat hingga 500 di kedua putaran. Pada 500, p95 riwayat 957 dan 854 ms, dashboard 977 dan 867 ms, portal 969 dan 852 ms. Margin dashboard pada putaran pertama hanya 23 ms. Angka ini tidak menetapkan kapasitas produksi.

## Perubahan

- Riwayat pribadi mengembalikan koneksi setelah pembacaan terakhir sebelum menyusun respons. Jalur tulis tetap memiliki sesi sendiri. [SQL riwayat](w10-sql.md) memuat halaman dan detail sekaligus.
- [Autentikasi](w10-api.md) menggunakan kembali struktur SQL dengan parameter baru. Keputusan akses tetap diperiksa setiap permintaan.
- [Cache Redis](w10-redis.md) terbatas pada agregat harian untuk lingkup tertentu. Cache dan ping adaptif tetap nonaktif secara bawaan.
- [Prosedur dan profil](../../../docs/PERFORMANCE_TESTING.md) mencatat antrean SQLAlchemy, waktu perintah dan CPU. P95 antrean di CSV merupakan nilai tertinggi di antara p95 masing-masing proses. Pengukuran p95 berbeda tidak dapat dikurangkan untuk menghitung komponen latensi lain.

## Hasil dua putaran

[CSV lengkap](w10-results.csv) berisi waktu dalam milidetik. Dua pemanasan tidak dihitung. Setiap pengujian memakai salinan kode aplikasi yang sama, 70% riwayat, 20% dashboard dan 10% portal. Satu Mac menjalankan pembangkit beban serta worker di loopback, dengan PostGIS amd64 pada Docker ARM dua vCPU. Variasi beban host dan urutan pengujian dapat memengaruhi hasil. Perbandingan dengan Gelombang 9 tidak mengisolasi dampak setiap perubahan.

Pada 1.000 permintaan serentak, seluruh 12 lonjakan mencapai overlap penuh dan menerima HTTP 200.

| Profil | P95 putaran 1 (ms) | P95 putaran 2 (ms) |
|---|---:|---:|
| direct | 4407,9 | 3504,2 |
| redis | 2755,4 | 2142,5 |
| tuned | 2997,7 | 1895,0 |
| compact | 1835,4 | 2131,0 |
| wide_first | 2942,8 | 2119,1 |
| wide (pengulangan) | 2894,8 | 2276,3 |

Sebanyak 31.200 permintaan terukur berhasil. Dua lonjakan 250 pada putaran kedua wide, awal dan pengulangan, gagal membuktikan overlap penuh. Keduanya tetap tercantum sebagai gagal. Verifikasi mencakup 43 tes konfigurasi dan pool lulus, satu uji lonjakan Redis opsional dilewati, dan 14 tes terisolasi lulus. Pengujian Redis sementara juga mencakup kedaluwarsa.

## Batas kapasitas

Pada compact 1.000, p95 waktu antre tertinggi per worker 1,66 dan 1,92 detik. Redis mencatat 194 dan 192 hit. PostgreSQL masih melayani 6.206 dan 6.208 perintah yang teramati. Kontainer database sendiri menggunakan 2,82 dan 3,41 detik CPU dengan dua vCPU tersedia. Empat proses API menggunakan 5,45 dan 5,93 detik CPU. Angka CPU mencakup seluruh lonjakan dan tidak menetapkan batas bawah p95.

Gunakan compact sebagai kandidat pembanding di staging. Ulangi pada PostgreSQL native, dua server nyata, pembangkit beban terpisah dan koneksi lewat load balancer dengan TLS. Verifikasi peran database terbatas, sesi web dan seluler, beban tulis, koreksi saat cache aktif dan operasi satu host sebelum memutuskan kapasitas produksi. Jangan mengaktifkan cache atau ping adaptif secara otomatis.
