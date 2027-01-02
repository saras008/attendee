# Gelombang 15 · Sinkronisasi HTTP bertingkat

[Tiket 38](issues/38-skala.md) tetap tertahan untuk perluasan. Dua proses API menerima kiriman lewat loopback, memakai Redis dan PostGIS sementara. Delapan pengirim mengulang tiap transaksi pada proses lain dengan ID batch baru. Pengujian memeriksa identitas, ID transaksi, GPS, bukti, jumlah permintaan Redis dan pengembalian koneksi. Inferensi wajah sintetis. Tidak ada perubahan pada aplikasi Android, API, ukuran pool atau batas akses produksi.

## Pengiriman pertama dan pengulangan

Pada [gelombang 14](perf-wave14.md) P95 antrean mendekati P95 sinkronisasi. Kami menguji apakah mendahulukan kiriman awal mengurangi waktu antrean. Dalam kontrol, setelah setiap kiriman awal, pengirim langsung mengulang transaksi. Pada eksperimen, pengirim mengosongkan antrean kiriman awal dahulu lalu memeriksa semua pengulangan. Pengukuran P95 sinkronisasi dimulai saat antrean dilepas hingga respons pertama. Waktu pengosongan mencakup seluruh pengulangan. Pemeriksaan durasi 600 detik kini juga berlaku sebelum mengirim pengulangan.

Jalankan dari akar proyek pada host khusus dengan kontainer lokal. Pastikan perintah pertama selesai sebelum memulai perintah kedua.

```sh
bash -c "$(cat scripts/test-isolated.sh)" scripts/test-isolated.sh --mobile-sync-http 50
bash -c "$(cat scripts/test-isolated.sh)" scripts/test-isolated.sh --mobile-sync-http 50 --first-pass
```

## Hasil lokal

| Profil | Diterima | Duplikat cocok | P95 antrean | P95 sinkronisasi | Pengosongan | Persiapan di luar lonjakan |
|---|---:|---:|---:|---:|---:|---:|
| Kontrol | 50/50 | 50/50 | 11,175 dtk | 13,2006 dtk | 13,765 dtk | 45,285 dtk |
| Kiriman awal lebih dulu | 50/50 | 50/50 | 5,7509 dtk | 6,0129 dtk | 7,190 dtk | 109,147 dtk |

[Ringkasan dua pengujian](perf-wave15.json) memuat 3.100 eksekusi SQL per pengujian, beban host, CPU dan memori tiap proses. Kontrol dijalankan sebelum penambahan kolom jadwal, menggunakan pengulangan langsung. Hasil eksperimen lebih cepat pada dua pengukuran ini. Beban host bersama berubah dan masing-masing profil hanya diukur sekali sehingga selisih tersebut belum bisa dikaitkan dengan perubahan jadwal. Periksa lagi dengan urutan dibalik pada host khusus.

Sebanyak 13 pengujian unit lulus melalui `.venv/bin/python -m unittest tests.test_scale_mobile tests.test_scale_workers`. Kedua uji HTTP di atas lulus secara terpisah. Pemeriksaan Ruff dan `bash -n scripts/test-isolated.sh` lulus.

## Kenaikan tingkat

[Peluncur](../../scripts/test-isolated.sh) kini menyediakan opsi eksplisit `--mobile-sync-http-through 5000` atau `--mobile-sync-http-through 10000` untuk operator yang telah mendapat izin beban besar. Setiap eksekusi mengulang prasyarat dengan lingkungan terpisah. [Pengendali](../../scripts/scale_mobile.py) menghentikan proses pada kegagalan pertama.

| Urutan | Profil | Akun | Transaksi unik dan jumlah pengulangan masing-masing |
|---|---|---:|---:|
| 1 | HTTP kontrol | 50 | 50 |
| 2 | TestClient standar tanpa pool klaster | 1.000 | 300 |
| 3 | HTTP kontrol | 1.000 | 300 |
| 4 | HTTP kontrol | 5.000 | 1.500 |
| 5 | HTTP kontrol jika dipilih | 10.000 | 3.000 |

Profil diagnostik langsung tetap terbatas pada 50 dan 1.000 akun. Opsi eksperimen HTTP hanya berlaku untuk 50 akun. Hasil eksperimen tidak memenuhi prasyarat. Setiap tahap harus keluar sukses dengan tepat satu ringkasan yang sesuai, penerimaan 100%, P95 maksimal 60 detik dan pengosongan maksimal 600 detik. Pengujian membandingkan waktu sebelum pembulatan. [Uji unit](../../tests/test_scale_mobile.py) mencakup ringkasan yang hilang, ambigu atau salah, kegagalan tahap standar, urutan, batas waktu dan penolakan loncatan langsung. Seluruh tingkat besar hanya diuji dengan simulasi keluaran proses.

Tunggu pengukuran standar 1.000 akun yang memenuhi target pada host khusus sebelum mempertimbangkan perluasan. Profil standar sebelumnya melewati batas. Hasil lokal tidak membuka izin produksi maupun keputusan 35. Untuk menghentikan eksperimen gunakan peluncur kontrol 50 tanpa opsi tambahan.
