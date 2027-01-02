# Gelombang 17 · Lint absensi

Ruff 0.17.8 melaporkan 34 temuan awal dan nol setelah perbaikan pada dua berkas [gelombang 16](perf-wave16.md). Pemeriksaan menggunakan aturan proyek tanpa pengecualian tambahan.

| Aturan | Awal | Perbaikan |
|---|---:|---|
| I001 | 2 | Urutan dan pengelompokan impor |
| UP017 | 29 | Alias UTC pada waktu sintetis |
| C408 | 1 | Literal kamus untuk jendela kerja |
| SIM102 | 1 | Gabungkan dua kondisi dengan evaluasi singkat |
| B017 | 1 | Periksa tipe dan kode kesalahan kantor lintas organisasi |

Pada [mesin absensi](../../app/attendance/services/attendance_engine.py), kondisi tetap membandingkan kebijakan hanya jika ada snapshot, versi kebijakan atau lokasi pengemudi. Daftar simbol impor dan pohon sintaks setelah normalisasi penggabungan kondisi sama dengan salinan saat awal gelombang. Bytecode fungsi `_prepare_context` juga sama. Tidak ada perubahan skema atau query.

Pada [uji absensi](../../tests/test_attendance_units.py), 18 nilai bawaan jendela kerja tetap sama. Kasus lintas organisasi kini meminta `ValidationError` dengan kode `unauthorized_office` sesuai [validasi geofence](../../app/attendance/services/geofence.py). Kegagalan koneksi atau kesalahan program tidak lagi memenuhi ekspektasi ini.

## Pemeriksaan statis

```sh
.venv/bin/ruff check --no-cache app/attendance/services/attendance_engine.py tests/test_attendance_units.py
git diff --check -- app/attendance/services/attendance_engine.py tests/test_attendance_units.py
```

Kedua pemeriksaan lulus. Regresi backend dijalankan terpisah untuk menghindari persaingan sumber daya dengan pengukuran kapasitas. Untuk mengulang pengujian terarah pada PostGIS sekali pakai, jalankan dari akar proyek.

```sh
bash -c "$(cat scripts/test-isolated.sh)" scripts/test-isolated.sh tests/test_attendance_units.py tests/test_attendance_api.py --show-capture=no --tb=short
```

[Regresi gelombang 17](regression-wave17.md) mencatat 14 tes attendance_units dan 20 tes attendance_api lulus, termasuk penolakan kantor lintas organisasi.
