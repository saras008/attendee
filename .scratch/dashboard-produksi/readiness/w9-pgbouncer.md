# Gelombang 9 · Eksperimen PgBouncer

## Cara mengulang secara lokal

Gunakan Docker lokal dan virtualenv proyek. Setiap perintah uji membuat database baru dengan data sintetis di tmpfs. Jalankan satu per satu agar beban antarprofil tidak bertumpuk.

```sh
docker pull postgres:16-alpine
docker pull edoburu/pgbouncer@sha256:4a8371e79d6627e74f553d0aaa8e4c5ace20e30034fb296e569b71c89c99e108
.venv/bin/python -m scripts.pgbouncer_drill
bash scripts/test-isolated.sh --tiered-1000 direct
bash scripts/test-isolated.sh --tiered-1000 idle
bash scripts/test-isolated.sh --tiered-1000 pgbouncer
```

`tests/pgbouncer_fixture.py` memeriksa mode test, ID kontainer, tmpfs, pemetaan port loopback dan penanda database sebelum menyambungkan jaringan sementara. Pemeriksaan penanda diulang lewat proxy. Kredensial sementara dikirim lewat stdin ke tmpfs di dalam kontainer. Profil ini memakai SCRAM dan koneksi lokal tanpa TLS. Compose produksi tetap sama.

## Parameter dan batas bukti

Biner lokal melaporkan PgBouncer 1.25.2. Mode transaksi membatasi PostgreSQL ke 16 koneksi saat uji HTTP dan satu saat simulasi isolasi. Batas 192 koneksi klien berlaku untuk koneksi dari aplikasi ke proxy. Jumlah permintaan HTTP serentak dapat lebih tinggi. Pelacakan 256 prepared statement protokol menjaga kompatibilitas dengan asyncpg. Setiap pelepasan backend menjalankan reset role, pengaturan sesi, cursor, LISTEN, advisory lock dan tabel sementara. Reset ini menambah biaya per transaksi. Lihat [konfigurasi PgBouncer](https://www.pgbouncer.org/config.html) untuk cakupan pelacakan dan perilaku reset.

Dalam pengujian lokal yang lulus, simulasi memeriksa dua klien SQLAlchemy terpisah dengan PID backend yang sama selama delapan transaksi. Kedua klien menguji commit dan rollback. Role pembaca dibatasi RLS pada tabel sintetis. Tanpa konteks organisasi hasil harus kosong. Dengan konteks lokal, hanya satu baris organisasi yang sesuai boleh terbaca. Setelah commit yang sengaja meninggalkan role, variabel sesi dan tabel sementara, transaksi berikutnya harus bersih. Hasil ini hanya mencakup kondisi yang diuji.

## Syarat sebelum penggunaan produksi

- Ulangi di staging dengan akun API nonpemilik tanpa BYPASSRLS, kebijakan aplikasi asli dan dua organisasi. Akun postgres pada simulasi hanya untuk fixture. Pastikan akses silang ditolak setelah commit, rollback dan pemutusan koneksi.
- Verifikasi sertifikat dan nama host di kedua sisi proxy. Uji aturan jaringan, pg_hba, rotasi kredensial dan failover. Pertahankan pemisahan role. Migrasi, administrasi, backup, worker dan konfirmasi replay tetap melalui jalur langsung.
- Pertahankan SET LOCAL dan pengaturan konteks dalam transaksi yang sama dengan kueri. Hindari ketergantungan pada state sesi antartransaksi. Uji ulang prepared statement setelah DDL dan pergantian primary.
- Bandingkan p95, throughput, galat, antrean klien dan koneksi backend pada kedua node dengan batas pool dan perangkat yang sama. Uji kondisi dingin, hangat dan satu node gagal. Kelulusan simulasi isolasi tidak membuktikan p95 satu detik. Pertahankan jalur langsung jika hasil memburuk.
