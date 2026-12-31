# Gelombang 4 · Keamanan API

31 Desember 2026 UTC · ruang kerja lokal dengan data sintetis. Tidak ada koneksi ke database aktif, perubahan layanan, pengiriman peringatan atau deployment.

## Perubahan

[Validasi identitas proses](../../../app/core/production.py) memisahkan akun PostgreSQL, kunci autentikasi API dan kata sandi inisialisasi. Proses API, migrasi, worker dan monitor menggunakan profil yang berbeda. Aplikasi menolak URL database yang mengubah identitas, kata sandi layanan yang sama, konfigurasi MFA atau CORS tidak sah, kunci penyimpanan salah dan nama slot replika tidak sah. Profil staging diperiksa terhadap database, cache, asal web dan slot khusus. Hanya API dan staging khusus dapat melayani HTTP.

[Konfigurasi](../../../app/core/config.py) menyembunyikan input pada pesan kesalahan validasi dan menyamarkan kredensial dalam representasi objek. [API](../../../app/main.py) menonaktifkan dokumentasi interaktif produksi dan menandai respons autentikasi dengan `private, no-store`. Prosedur ada di [panduan pengamanan](../../../docs/PRODUCTION_HARDENING.md). Saat gagal, pertahankan artefak sebelumnya dan perbaiki konfigurasi melalui pemilik kredensial sebelum menjalankan ulang pemeriksaan.

## Verifikasi

- 83 uji lulus dalam 13,14 detik melalui `python -m pytest --noconftest -q` untuk `test_production_process.py`, `test_config.py`, `test_security.py`, `test_receipt_durability.py` dan `test_sync_media_service.py`. Python 3.14, direktori sementara di luar proyek, konfigurasi sintetis dan tanpa startup worker. Ada peringatan deprekasi pytest-asyncio.
- Model Compose sintetis dengan seluruh profil dan `--no-env-resolution` memuat konfigurasi 10 layanan produksi serta API staging dalam subprocess terpisah. Impor API dan bootstrap lulus. `python3 scripts/check-staging.py` lulus. Ini belum menguji izin database nyata atau alur login operator.
- `bash scripts/scan_dependencies.sh` keluar 1. pip-audit melaporkan Pillow 13.0.0 CVE-2026-137940 tanpa versi perbaikan tercantum. npm audit nol temuan. Flutter analyze lulus. Rilis ditahan sampai pemindaian serta pengujian kandidat terverifikasi. Tidak ada pengecualian pemindaian.
