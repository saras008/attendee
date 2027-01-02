# Gelombang 10 · Riwayat pribadi

Endpoint GET `/api/v1/attendance/records/me` untuk halaman biasa membaca ID halaman, total, nama pegawai, lokasi, shift, keputusan terbaru, pengecualian dan upaya geofence dalam satu pernyataan PostgreSQL. Subkueri ID membatasi organisasi dan pegawai dari konteks server serta rentang tanggal sebelum detail terpasang. Urutan tetap tanggal kehadiran, waktu penerimaan dan ID menurun. Keempat variasi struktur kueri mengikuti ada tidaknya batas tanggal. Parameter dan hasil pengguna selalu dimuat per permintaan.

Untuk halaman terisi tanpa roster, pengujian membatasi perintah sesudah autentikasi dari tiga menjadi dua, termasuk pembentukan konteks tenant. Roster masih menggunakan satu pembacaan tambahan, demikian juga hitung total halaman kosong setelah halaman pertama. Jalur active_only tetap memilih catatan yang sedang berlangsung secara terpisah. Sesi baca pribadi dikembalikan sebelum pemformatan respons. Tidak ada perubahan skema.

Pengujian berikut lulus pada PostGIS sekali pakai dengan data sintetis.

```sh
bash scripts/test-isolated.sh tests/test_capacity_sql.py \
  tests/test_attendance_api.py::test_checkout_geofence_rejection_and_review_preserve_confirmed_check_in \
  tests/test_attendance_api.py::test_enrolled_employee_checks_in_without_biometric_when_feature_disabled
```

Cakupan meliputi keputusan organisasi lain, tanggal awal dan akhir, halaman kosong, pelepasan koneksi serta rincian geofence. SQL dikompilasi untuk PostgreSQL asyncpg. Belum ada pengukuran `EXPLAIN (ANALYZE, BUFFERS)` pada volume staging yang representatif. Periksa jumlah pengulangan lateral, biaya hitung total dan pemindaian pengecualian ketika satu pegawai memiliki riwayat panjang sebelum memutuskan penambahan indeks.
