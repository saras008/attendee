# Sinkronisasi 1.000 akun · gelombang 18

**Tahan kenaikan beban.** Kedua pengujian standar melewati batas P95 60 detik. Keduanya memakai NullPool yang membuka koneksi baru per permintaan. Dua pengujian pendamping dengan pool API memenuhi ambang lokal. Nilai ini tidak menggantikan hasil standar.

## Perbandingan

Masing-masing pengujian memakai 1.000 akun sintetis, 300 transaksi, delapan pengirim dan pengulangan langsung. Setiap kali, 300 transaksi diterima untuk ditinjau dan 300 pengulangan cocok. Tidak ada pengiriman yang tertinggal. Seluruh pengosongan antrean selesai dalam batas 600 detik. Data [standar lebih dulu](perf-wave18.json) dan [pool lebih dulu](perf-wave18-reverse.json) berasal dari salinan kode yang memiliki sidik SHA-256 identik. Pemantauan kontainer uji tidak mendeteksi tumpang tindih atau galat.

| Putaran dan urutan | Profil | P95 antrean (dtk) | P95 API (dtk) | P95 sinkronisasi (dtk) | Selesai termasuk retry (dtk) | Koneksi baru selama lonjakan | CPU proses (dtk) | RSS puncak (MiB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 1a | Standar | 96,415 | 3,351 | 97,754 | 101,574 | 600 | 26,93 | 318,94 |
| 1b | Pool API | 17,269 | 0,511 | 17,630 | 18,480 | 4 | 18,01 | 325,22 |
| 2a | Pool API | 17,936 | 0,541 | 18,560 | 19,371 | 4 | 18,32 | 304,64 |
| 2b | Standar | 79,493 | 2,369 | 80,761 | 84,628 | 600 | 25,61 | 306,02 |

P95 sinkronisasi mencakup waktu tunggu hingga penerimaan pertama. Persentil komponen tidak dijumlahkan. Persiapan akun dan sesi dikeluarkan. Jumlah koneksi baru mulai dihitung saat lonjakan sehingga koneksi yang sudah dipakai selama persiapan tidak masuk hitungan. Pemakaian puncak mencapai delapan pada setiap profil.

[Gelombang 17](perf-wave17.md) mencatat 18.600 perintah SQL dan P95 standar 72,3848 detik. Setelah [optimasi sesi](db-wave18.md) dan [pembacaan ulang](sync-wave18.md) setiap profil memakai 17.100 perintah, turun 1.500 atau 8,06%. Kedua pengukuran standar justru lebih lambat dari sebelumnya. Perubahan beban host dan jumlah sampel membatasi kesimpulan sebab-akibat. Penggunaan ulang koneksi memberi hasil lokal lebih cepat pada dua urutan. [Konfigurasi klaster](../../docs/CLUSTER_DEPLOYMENT.md) sudah menyediakan pool per proses. Tidak ada perubahan konfigurasi server.

## Reproduksi

Dari akar repositori, jalankan berurutan saat tidak ada regresi berat lain. Setiap perintah memakai dua PostGIS sementara. Kode keluar 1 menunjukkan ada profil tertahan.

```sh
.venv/bin/python -m scripts.compare_sync --standard-first
.venv/bin/python -m scripts.compare_sync
```

Peluncur pembanding kini menyertakan dependensi isolasi Compose, workflow dan konfigurasi pytest. Peluncur bertingkat memeriksa keluaran lengkap, urutan pengulangan dan profil. Hasil kosong, ganda atau tes dilewati tidak membuka tingkat berikutnya.

Kedua profil memakai FastAPI TestClient satu proses dengan bukti sintetis. Belum mengukur HTTP multiproses di host setara produksi. Ulangi standar pada host khusus sebelum kualifikasi HTTP 1.000, 5.000 atau 10.000. Pertahankan pemeriksaan akses, pengulangan dan ambang waktu yang sama.
