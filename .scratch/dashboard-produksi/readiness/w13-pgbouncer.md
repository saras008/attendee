# Gelombang 13 · PgBouncer per server

Lapisan opsional `docker-compose.cluster-pgbouncer.yml` hanya untuk pengujian profil `32cpu128gb`. Tambahkan sebagai berkas terakhir di `COMPOSE_FILE` pada masing-masing host staging. Pertahankan URL langsung ke penulis pada kedua host. Hanya engine permintaan API yang mengganti tujuan ke `pgbouncer:6432`. Konfirmasi replay, migrasi, worker, monitor dan cadangan tetap memakai PostgreSQL langsung. Tidak ada port PgBouncer yang diterbitkan ke host.

Siapkan sertifikat khusus dengan SAN DNS `pgbouncer` per host, ditandatangani CA klaster. Masukkan PEM sertifikat dan kunci privat terpisah sebagai base64 di `PGBOUNCER_TLS_CERT_B64` dan `PGBOUNCER_TLS_KEY_B64`. Jangan gunakan kunci privat PostgreSQL atau CA. Sertifikat PostgreSQL penulis harus mencakup DNS `postgres` dan IP privat primary. Saat promosi, sertifikat penulis baru harus mencakup keduanya. Kegagalan TLS menghentikan jalur ini tanpa fallback ke koneksi tanpa verifikasi.

Setiap host menerima maksimum 80 koneksi klien termasuk pemeriksaan kesehatan dan pergantian proses. Batas backend 32 per host mempertahankan anggaran 64 koneksi permintaan gabungan. Delapan proses dengan empat koneksi masing-masing tidak otomatis memperoleh latensi lebih baik dari PgBouncer. Bandingkan dengan koneksi langsung pada beban sama. Pengaturan menggunakan SCRAM, transaksi dengan reset keadaan sesi dan pelacakan pernyataan siap pakai. Jangan tambahkan operasi yang mengharuskan koneksi fisik sama lintas transaksi.

Uji lokal dengan Docker dan OpenSSL memakai kontainer sementara dan hanya data sintetis. Gunakan image postgres:16-alpine serta digest PgBouncer pada overlay.

```sh
RUN_CLUSTER_PGBOUNCER=1 .venv/bin/python -m pytest --noconftest -q tests/test_cluster_pgbouncer.py
```

Untuk menonaktifkan, keluarkan overlay dan buat ulang API secara bergiliran setelah mengalihkan trafik dari host terkait. Setelah verifikasi kesehatan koneksi langsung, hentikan layanan PgBouncer yang tidak lagi digunakan. Jangan menghapus volume PostgreSQL atau Redis.

Hasil lokal Gelombang 13 menunjukkan 9 tes lulus dalam 94,11 detik, termasuk uji Docker. Dua rute menuju penulis diuji bergantian melalui DNS dan IP privat. Setiap rute memakai delapan engine SQLAlchemy dengan empat koneksi per engine, lalu 1.000 transaksi untuk memeriksa TLS, peran dan isolasi konteks setelah commit maupun rollback. Durasi tersebut mencakup persiapan dan pembersihan kontainer. Pengujian ini belum mengukur P95 HTTP untuk 1.000 pengguna serentak atau failover dua host fisik.
