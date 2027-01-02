# Gelombang 11 · Riwayat pribadi di PostgreSQL

Riwayat biasa melalui GET `/api/v1/attendance/records/me` mengambil satu proyeksi untuk pegawai dan organisasi yang telah diverifikasi. PostgreSQL menghitung total dengan `count(*) over ()` sebelum membatasi halaman. Hanya baris halaman tersebut yang digunakan untuk mencari pengecualian, percobaan geofence dan persetujuan terbaru. Nama dan nomor pegawai terikat pada ID pegawai serta organisasi. Urutan tanggal, waktu penerimaan dan ID tetap sama. Kolom koordinat, kunci idempotensi dan rincian perjalanan tidak lagi dipilih dari tabel absensi. Metadata verifikasi dan kebijakan tetap diperlukan untuk menghitung versi peninjauan di backend.

Jalur ini tidak membentuk objek ORM pegawai maupun catatan lengkap. Halaman kosong setelah halaman pertama masih memerlukan kueri total terpisah. Roster tetap memerlukan pembacaan tambahan. Jalur `active_only` dan alur perubahan absensi tetap memakai model ORM. Tidak ada perubahan skema.

Pada data produksi, periksa pemakaian memori operasi jendela dan sort ketika seorang pegawai memiliki riwayat bertahun-tahun. Total tepat membutuhkan pembacaan seluruh baris yang cocok walaupun halaman hanya berisi 20 catatan. Jika lebar data kebijakan atau verifikasi tinggi, ukur blok sementara dan dampak terhadap latensi sebelum aktivasi.

## Verifikasi lokal

Kompilasi dialek PostgreSQL asyncpg berhasil untuk keempat kombinasi tanggal. SQL tanpa filter tanggal menggunakan satu `FROM attendance_records` dibanding tiga pada pernyataan sebelumnya. Ini hitungan referensi SQL, bukan ukuran waktu eksekusi. Tiga tes regresi PostGIS sintetis lulus untuk salinan kueri baru dengan pemformatan respons sebelumnya. Pengujian ini mencakup pemisahan organisasi, hasil kosong, halaman kedua, batas tanggal, pelepasan koneksi, geofence dan absensi aktif.

```sh
bash scripts/test-isolated.sh tests/test_capacity_sql.py \
  tests/test_attendance_api.py::test_checkout_geofence_rejection_and_review_preserve_confirmed_check_in \
  tests/test_attendance_api.py::test_enrolled_employee_checks_in_without_biometric_when_feature_disabled
```

Tes kandidat mengulang pernyataan SELECT dan parameter yang diterima driver melalui EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON). Pada fixture dua baris, PostgreSQL mengembalikan dua baris dan tidak menulis blok sementara. Ini memverifikasi rencana dapat dijalankan. Biaya pemindaian untuk riwayat panjang masih perlu diukur pada data staging yang representatif.
