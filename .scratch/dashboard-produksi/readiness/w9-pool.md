# Gelombang 9 · Pemeriksaan koneksi PostgreSQL saat lonjakan

## Cakupan

Pool permintaan API memakai pemeriksaan bawaan SQLAlchemy pada setiap peminjaman ulang jika `DB_POOL_PING_IDLE_MS` tidak ditetapkan atau bernilai `0`. Gunakan angka desimal 0–1000. Nilai kosong eksplisit ditolak oleh validator. Pemantau, pekerja antrean dan pool konfirmasi replay tetap memakai pemeriksaan penuh. Batas jumlah koneksi dan timeout sebelumnya tetap berlaku.

Profil uji dapat memakai nilai `500` milidetik. Setiap peminjaman memeriksa status lokal socket asyncpg. Koneksi baru telah menjalani handshake. Bila waktu sejak pengembalian koneksi kurang dari batas, aplikasi melewatkan transaksi pemeriksaan tambahan. Pada versi driver terpasang transaksi pemeriksaan asyncpg membuka transaksi, menjalankan probe lalu melakukan rollback. Setelah batas tercapai, pemeriksaan memakai metode ping dialek SQLAlchemy kembali. Pengembalian koneksi tetap menjalankan prosedur reset standar. Tidak ada cache identitas, hak akses atau isi kueri.

Jika socket sudah tertutup atau pemeriksaan mendeteksi putus koneksi, SQLAlchemy dapat menggantinya sebelum menyerahkan koneksi ke peminjam. Putus jaringan yang belum terdeteksi secara lokal dapat membuat kueri pertama gagal selama interval singkat tersebut. Transaksi yang sudah dimulai tidak diulang otomatis. Jangan mengaktifkan pengaturan di produksi sebelum simulasi idle timeout, pemutusan koneksi, pergantian primary dan kegagalan PgBouncer pada staging. Kembalikan ke nol jika rasio galat meningkat. Ukur efeknya pada p95 dan rasio galat dengan pool yang ukurannya sama.

## Bukti lokal

`python -m pytest --noconftest -q tests/test_pool_ping.py tests/test_pool_limits.py` meluluskan 29 pengujian offline. Antrean SQLAlchemy asli dengan driver tiruan mengembalikan 1.000 pinjaman berurutan dalam jendela aktif dengan 1.000 reset, 1.000 pemeriksaan lokal dan tanpa ping jaringan. Pada batas idle, satu ping dijalankan. Pengujian meliputi penolakan nilai ilegal, penggantian socket tertutup dan propagasi galat selain koneksi putus. Pengujian ini tidak mengukur latensi jaringan nyata. Hasil uji HTTP terpisah memerlukan pembandingan pada perangkat dan data yang sama.
