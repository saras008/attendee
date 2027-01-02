# Gelombang 10 · CPU autentikasi

Tiga pernyataan SQLAlchemy memakai struktur tetap per proses untuk kelayakan pengguna, peran web dan registrasi MFA. Setiap pemanggilan mengikat ulang ID pengguna serta ID organisasi sesuai kebutuhan. PostgreSQL tetap memeriksa status pegawai dan waktu efektif pemberhentian dengan `now()`. Aplikasi tetap memverifikasi token, versi, hak akses, keluarga sesi, masa berlaku dan pencabutan menurut jenis sesi. Tidak ada cache hasil otorisasi, ID pemohon atau kredensial lintas permintaan.

Pengukuran lokal `timeit` untuk konstruksi pernyataan kelayakan berdasarkan ID menghasilkan minimum 168,37 μs per panggilan, dibandingkan 0,175 μs untuk pengambilan struktur siap pakai dan pembuatan kamus parameter. Masing-masing pengukuran memakai tiga putaran berisi 500 panggilan setelah pemanasan. Nilai ini hanya mencakup pekerjaan Python sebelum eksekusi SQL. P95 HTTP tetap harus diukur terpisah.

Dua tes sintetis di `tests/test_access_query_reuse.py` lulus untuk pergantian pengguna, versi token, perubahan kelayakan, peran dan registrasi MFA. Tiga pernyataan berhasil dikompilasi dengan dialek PostgreSQL asyncpg. Uji HTTP bertingkat memakai token sintetis tanpa audience. Verifikasi sesi web dan seluler di staging tetap diperlukan.
