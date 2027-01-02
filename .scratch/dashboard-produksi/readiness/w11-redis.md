# Gelombang 11 · Redis saat permintaan bersamaan

Pembaca agregat harian yang sudah lolos autentikasi dan pemeriksaan cakupan dapat memakai hasil satu operasi yang sedang berjalan pada worker yang sama. Kunci [Gelombang 10](w10-redis.md) dan event loop harus sama. Akses tanpa kunci, termasuk ketika TTL nol, tetap menjalankan pembacaan mandiri. Worker lain dan host lain tetap menggunakan Redis bersama.

Permintaan pertama menjalankan pembacaan Redis, SQL bila diperlukan, dan penulisan Redis opsional. Pembaca lain menunggu paling lama 50 ms. Bila batas waktu tercapai, pemilik operasi dibatalkan atau kueri gagal, pembaca lain menggunakan sesi SQL masing-masing. Pembatalan pembaca tidak membatalkan pemilik operasi. Tidak ada tugas latar yang memakai sesi permintaan. Entri proses dihapus saat operasi berakhir. TTL Redis tetap mengikuti pengaturan lama.

Delapan tes lulus dengan `.venv/bin/python -m pytest --noconftest -q tests/test_dashboard_cache.py`. Pada delapan pemanggilan sintetis bersamaan dengan kunci sama, tercatat satu GET Redis tiruan. Saat entri belum tersedia, hanya satu kueri agregat dan satu SET dipanggil. Tes juga mencakup pemisahan kunci, pembatalan pembaca dan pemilik operasi, batas tunggu, kegagalan SQL serta cache rusak. Ruff lulus.

Statistik Redis menghitung operasi terhadap Redis. Jumlah hit dan miss dapat lebih rendah daripada jumlah permintaan dashboard. Bukti uji unit ini tidak menetapkan p95 HTTP atau kinerja lintas host.
