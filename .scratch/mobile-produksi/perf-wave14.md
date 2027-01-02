# Gelombang 14 · Latensi sinkronisasi dan koneksi database

Tiket [38](verification-38.md) tetap tertahan. Eksperimen di bawah membatasi beban pada 50 akun aktif. Hasil ini tidak menggantikan uji 1.000 akun [gelombang 13](perf-wave13.md), profil standar maupun kondisi produksi.

## Perubahan yang diuji

[Resolver kebijakan](../../app/attendance/services/policy.py) sebelumnya membaca kebijakan kantor dan kebijakan umum organisasi dalam dua perintah bila kantor tidak memiliki kebijakan khusus. Keduanya kini dicari dalam satu perintah. Filter organisasi, status aktif serta batas tanggal awal inklusif dan tanggal akhir eksklusif berlaku sebelum pemeringkatan. Urutkan kebijakan lokasi lebih dulu, kemudian tanggal berlaku dan waktu pembuatan terbaru. Jalur kebijakan berversi tidak diubah. Tanpa perubahan skema, konfigurasi pool, durasi izin atau ambang kelulusan.

[Pengujian HTTP](../../tests/test_mobile_sync_http.py) memakai PostGIS sementara berpenanda, Redis, dua proses API, delapan pengirim dan dua pool masing-masing delapan koneksi tanpa overflow. Setiap kiriman diulang di proses lain, memakai batch baru. Proses memeriksa ID transaksi, isolasi pemilik, bukti, GPS dan jumlah penggunaan Redis. Login, pengisian akun dan persiapan tidak masuk pengukuran. Koneksi memakai loopback dan inferensi sintetis.

- acquire mencakup waktu mendapatkan koneksi, termasuk pembukaan koneksi dan pemeriksaan keaktifan bila diperlukan. Angka ini tidak semata-mata waktu menunggu slot. full_at_acquire menghitung permintaan saat semua slot terpakai pada awal peminjaman.
- held mengukur durasi dari checkout hingga checkin. statement mengukur waktu sisi klien di antara dua event eksekusi kursor SQLAlchemy. Waktu ini juga meliputi latensi transport, driver dan penjadwalan proses. Tidak mengukur CPU PostgreSQL secara langsung.
- Waktu total dijumlahkan lintas permintaan paralel dan dapat melebihi durasi keseluruhan. P95 per proses tidak dijumlahkan. Antrean adalah selisih sejak pelepasan bersama hingga pengirim mengambil tugas, termasuk pengaruh retry sebelumnya.

## Reproduksi

Jalankan dari akar proyek. Untuk kontrol, gunakan instrumentasi baru dan versi resolver sebelum perubahan di salinan terpisah. Gunakan perintah HTTP yang sama setelah perubahan. Pastikan tidak ada pekerjaan berat bersamaan.

```sh
bash -c "$(cat scripts/test-isolated.sh)" scripts/test-isolated.sh tests/test_sync_lookup.py tests/test_attendance_policy_bootstrap.py tests/test_attendance_continuity.py::test_signed_sync tests/test_driver_mobile.py tests/test_attendance_units.py --show-capture=no
bash -c "$(cat scripts/test-isolated.sh)" scripts/test-isolated.sh --mobile-sync-http 50
```

## Hasil kontrol dan perubahan

Pada 2 Januari 2027 WIB, basis 86b6f0a dengan perubahan lokal. [Data agregat](perf-wave14.json) memuat hasil tanpa log mentah. Kedua peluncur dan kedua uji HTTP keluar dengan kode 0, masing-masing empat peringatan deprekasi. Masing-masing menerima 50 transaksi unik dan mengenali 50 pengulangan, 100% berhasil tanpa duplikasi. Kedua uji mengembalikan seluruh 100 pinjaman. Dua sampel terakhir tiap pelaksanaan menunjukkan empat kontainer PostGIS termasuk fixture di host bersama. Beban host satu menit di awal dan akhir lonjakan adalah 11,08–10,76 pada kontrol dan 10,18–11,14 sesudah perubahan.

| Ukuran | Kontrol | Setelah perubahan |
|---|---:|---:|
| Eksekusi SQL | 3.200 | 3.100 |
| Koneksi fisik dibuka, per proses | 8 dan 5 | 7 dan 7 |
| Puncak pinjaman, per proses | 7 dan 5 | 7 dan 7 |
| Peminjaman mulai saat pool penuh | 0 | 0 |
| P95 memperoleh koneksi per proses (ms) | 190,9 dan 191,0 | 652,2 dan 1.091,7 |
| P95 durasi pinjaman per proses (ms) | 1.102,8 dan 1.095,6 | 2.954,5 dan 2.820,7 |
| P95 eksekusi SQL per proses (ms) | 16,5 dan 13,0 | 93,3 dan 106,0 |
| Waktu kursor dibagi waktu pinjaman | 84,10% | 90,85% |
| P95 antrean pengirim (detik) | 3,4196 | 10,0900 |
| P95 API (detik) | 1,5681 | 5,1586 |
| P95 sinkronisasi (detik) | 3,7184 | 10,9323 |
| Antrean selesai dengan pengulangan (detik) | 3,849 | 11,457 |

Penggunaan slot tidak menunjukkan kebutuhan menambah ukuran pool pada pengujian ini. Latensi per perintah dan waktu mendapatkan koneksi meningkat walau jumlah perintah turun 3,125%. Percobaan berurutan pada mesin bersama belum memisahkan pengaruh jaringan virtual, persaingan CPU, perubahan lain atau perbedaan beban PostgreSQL. Jangan menyimpulkan percepatan HTTP dari pengurangan kueri. Ulangi profil standar serta pengukuran pada host khusus dengan pengamatan statistik server sebelum menaikkan tingkat.

[Tes penghitung](../../tests/test_sync_lookup.py) menunjukkan dua eksekusi untuk fallback sebelum perubahan dan satu sesudah perubahan. Rangkaian regresi terarah lulus 27 kasus termasuk batas tanggal, prioritas lokasi, organisasi berbeda, absensi bertanda tangan dan pengemudi, dengan dua peringatan deprekasi. Ruff lulus untuk ketiga berkas tes. Pada modul policy.py masih ada I001 dan dua BLE001 yang juga muncul pada versi awal. Pemulihan perubahan cukup mengembalikan fungsi resolve_policy, lalu jalankan regresi fungsional dengan ekspektasi jumlah kueri kontrol.

## Eksperimen berpasangan khusus resolver

[Perbandingan terisolasi](../../tests/test_policy_latency.py) memakai satu transaksi, satu koneksi PostGIS dan dua kantor sintetis. Satu kantor memakai aturan organisasi dan satu mempunyai aturan kantor lebih lama yang harus tetap menang. Setiap pasangan menjalankan resolver lama dan baru bergantian AB lalu BA. Urutan jalur pertama dibalik setiap dua pasangan. Delapan pasangan pemanasan per jalur dikeluarkan dari statistik. Pengujian memeriksa hasil serta jumlah eksekusi SQL setiap kali. Waktu mencakup pembuatan kueri, driver dan pembacaan hasil pada klien, tanpa antrean HTTP atau pembukaan koneksi.

```sh
bash -c "$(cat scripts/test-isolated.sh)" scripts/test-isolated.sh tests/test_policy_latency.py -s --show-capture=no
```

| Jalur | SQL lama → baru | Median lama → baru (ms) | P95 lama → baru (ms) | Median selisih per pasangan (ms) | Lebih cepat |
|---|---:|---:|---:|---:|---:|
| Aturan organisasi | 2 → 1 | 15,8908 → 7,9808 | 47,1940 → 26,5525 | −8,9534 | 83/100 |
| Aturan kantor | 1 → 1 | 7,7982 → 8,2203 | 27,7304 → 24,7668 | −0,2303 | 52/100 |

Lulus satu tes dengan dua peringatan deprekasi. Jalur organisasi memperlihatkan penurunan latensi pada sampel ini. Jalur kantor tidak menunjukkan perubahan konsisten. Median selisih dihitung dari masing-masing pasangan, sehingga bisa berbeda dari selisih dua median. Hasil pada data kecil di mesin bersama tidak memprediksi kinerja pada banyak versi kebijakan atau latensi keseluruhan sinkronisasi.
