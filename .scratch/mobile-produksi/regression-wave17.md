# Regresi backend dan Flutter · Gelombang 17

Mulai 2 Januari 2027 pukul 01.04 WIB. Pengujian lokal memakai perubahan di ruang kerja saat perintah dimulai. Tanpa perangkat, DNS publik, Firebase native, pengguna nyata atau akses database pengembangan dan produksi.

## Cakupan dan pengulangan

[Manifest 198 modul](regression-wave17.csv) mencatat urutan tiap bagian. Setiap proses [peluncur](../../scripts/test-isolated.sh) membuat satu PostGIS lokal baru dengan data tmpfs, port loopback acak, penanda dan folder kerja tersendiri. Fixture memverifikasi tujuan sebelum membuat ulang tabel. Tiga bagian berjalan paralel sehingga cakupan gabungan tidak menguji interaksi antarbagian dalam satu proses. Dari akar proyek, ulangi tiap bagian memakai nilai 1, 2 lalu 3 pada parameter bagian.

```bash
bagian=1
manifest=.scratch/mobile-produksi/regression-wave17.csv
bash -c "$(cat scripts/test-isolated.sh)" scripts/test-isolated.sh \
  $(awk -F, -v n="$bagian" '$1 == n {print $2}' "$manifest") \
  -v --show-capture=no -rs --durations=10
bash scripts/mobile-regression.sh mobile
```

Peluncur mencakup modul compare_sync dan staging_capacity yang dibutuhkan pengumpulan tes. Konfigurasi pytest, skrip pemeriksaan urutan beban dan empat berkas Compose produksi ikut disalin. HOME sementara hanya menerima tautan executable plugin Docker Compose jika terpasang di direktori pengguna. Kredensial dan konfigurasi pengguna tidak disalin. Pemeriksaan Compose memakai nilai sintetis.

## Hasil

| Bagian | Terkumpul | Lulus | Gagal | Dilewati | Peringatan | Durasi pytest |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 396 | 390 | 4 | 2 | 141 | 1.426,59 dtk |
| 2 | 317 | 313 | 2 | 2 | 61 | 1.376,91 dtk |
| 3 | 358 | 352 | 2 | 4 | 55 | 1.397,33 dtk |
| Total awal | 1.071 | 1.055 | 8 | 8 | 257 | paralel |

Kedua modul terkait lint lulus pada pengujian pertama, termasuk 14 kasus attendance_units dan 20 kasus attendance_api. Peluncur mengembalikan 1 untuk ketiga bagian backend. Jam host bergerak maju beberapa jam saat tes berjalan meski durasi pytest sekitar 23–24 menit per proses. Sejumlah respons API menghasilkan 401, sehingga masa berlaku token mungkin terpengaruh. Kasus lain menghasilkan kolom respons hilang, hasil visibilitas tak sesuai dan kegagalan impor tests.test_auth_placement dalam pengujian structure. Penyebab seluruh kegagalan belum dapat dipastikan.

Flutter selesai dengan kode keluar 0. Analisis bersih dalam 6,3 detik, 1 tes kontrak lintas bahasa, 23 tes segmen dan jurnal staging, serta 323 tes aplikasi lulus.


## Pengulangan delapan kegagalan

Semua delapan kasus lulus pada pengulangan terarah tanpa mengubah kode produk, impor fixture, waktu berlaku atau ekspektasi. Bagian pertama mengulang tiga kasus dan lulus dalam 20,09 detik. Bagian kedua mengulang lima kasus beserta satu pendamping dan lulus dalam 48,49 detik. Kedua proses keluar 0 dengan masing-masing dua peringatan. Hasil ini tidak setara dengan regresi lengkap hijau dalam satu eksekusi. Ulangi semua bagian dengan jam host stabil sebelum persetujuan.

```bash
bash -c "$(cat scripts/test-isolated.sh)" scripts/test-isolated.sh \
  tests/test_reports_api.py::test_overtime_decision_scope \
  tests/test_web_security.py::test_hr_mfa_management \
  tests/test_web_security.py::test_web_invalid_grant_ends_session --show-capture=no -rs
bash -c "$(cat scripts/test-isolated.sh)" scripts/test-isolated.sh \
  tests/test_qualifications.py::test_hr_document_lifecycle_and_site_requirements \
  tests/test_shifts_api.py::test_migration_review_preserves_inactive_status \
  'tests/test_shift_swaps.py::test_shift_exchange[revision]' \
  tests/test_structure.py --show-capture=no -rs
```

## Mode opsional

```bash
bash -c "$(cat scripts/test-isolated.sh)" scripts/test-isolated.sh --passkey-restore https://attendance.griyaresikmandiri.com
bash -c "$(cat scripts/test-isolated.sh)" scripts/test-isolated.sh --redis-burst
bash -c "$(cat scripts/test-isolated.sh)" scripts/test-isolated.sh --outage-drill
```

- Chromium virtual dan dua PostGIS sementara, satu kasus lulus dalam 15,22 detik dengan dua peringatan. Pada 0128_sick_receipt, pemulihan hingga profil dapat diakses kembali membutuhkan 4,653 detik. Browser mencegat origin secara lokal. Hasil ini tidak membuktikan TLS publik, BFF nyata atau pemulihan lintas host.
- Redis burst, 10 lulus dalam 0,24 detik dengan 29 peringatan. Dari 1.000 permintaan, 700 diterima dan 300 mendapat HTTP 429 sesuai batas. Pengukuran ini terpisah dari kualifikasi kapasitas akun.
- Uji gangguan Redis dan PostGIS, 11 lulus dalam 41,49 detik dengan dua peringatan. Mencakup antrean prioritas, pemeriksaan layanan, konfirmasi SOS setelah standby terlambat, notifikasi simulasi dan pengingat masa berlaku.

Ketiga mode di atas keluar 0 dan mencakup tiga kasus yang semula dilewati. Jangan menjumlahkan kelompok yang saling tumpang tindih. Lima kasus khusus lainnya memerlukan mode terpisah untuk kapasitas HTTP serentak, sinkronisasi HTTP seluler, kapasitas pilot, HAProxy dan PgBouncer. Kualifikasi kapasitas dilaporkan oleh jalur lain.
