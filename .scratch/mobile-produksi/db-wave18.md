# Gelombang 18 · Satu pembacaan identitas dan sesi mobile

[Tiket 38](issues/38-skala.md) · [Pengukuran awal](perf-wave17.md)

[Dependensi autentikasi](../../app/core/dependencies.py) kini memeriksa pengguna yang memenuhi syarat dan keberadaan sesi mobile terdaftar dalam satu SELECT dengan EXISTS. [Predikat bersama](../../app/core/device_sessions.py) mengikat keluarga sesi dan perangkat pada pengguna, organisasi, serta pegawai aktif. Token harus belum dicabut dan belum kedaluwarsa. Pemeriksaan versi token tetap berjalan. Hanya struktur SQL yang dipakai ulang. Waktu, ID dan keputusan otorisasi diperiksa kembali setiap permintaan.

Saat menulis absensi sensitif, API tetap mengunci pengguna dengan FOR SHARE lalu memeriksa ulang sesi menggunakan perintah terpisah. [Tes PostGIS](../../tests/test_device_sessions.py) mengukur satu perintah SQL saat autentikasi awal endpoint sinkronisasi, menolak ID keluarga, perangkat dan pengguna yang berbeda, lalu mencabut keluarga lewat transaksi lain. Pemeriksaan setelah kunci menolak penulisan dengan 401. Penggunaan selanjutnya juga ditolak.

Penghematan yang diharapkan pada 300 kiriman dan 300 pengulangan dengan sesi mobile terdaftar adalah 600 pembacaan awal. Ini estimasi untuk jalur autentikasi. Pengukuran keseluruhan juga mencakup perubahan sinkronisasi. Jumlah koneksi, ukuran pool, transaksi, migrasi, protokol API dan profil benchmark tidak diubah oleh pekerjaan ini.

## Pengulangan

Dari akar proyek, jalankan pada PostGIS sekali pakai.

```sh
bash -c "$(cat scripts/test-isolated.sh)" scripts/test-isolated.sh \
  tests/test_device_sessions.py::test_mobile_sync_uses_one_access_read_and_rechecks_revocation_after_lock \
  tests/test_access_query_reuse.py \
  tests/test_device_sessions.py::test_migrated_sessions_and_legacy_reset \
  tests/test_device_proofs.py::test_terminated_employee_cannot_reuse_registered_device \
  tests/test_web_security.py::test_web_roles_and_mobile_separation \
  'tests/test_attendance_continuity.py::test_signed_sync[False-False]' \
  --show-capture=no --tb=short
```

Tujuh kasus lulus dalam 39,37 detik dengan 20 peringatan. Pemeriksaan git diff --check lulus. Ruff bersih pada device_sessions.py. Masih ada lima temuan B008 pada penggunaan Depends di dependencies.py serta tiga temuan lama pada test_device_sessions.py di luar uji tambahan. Belum ada pengujian pada server produksi.
