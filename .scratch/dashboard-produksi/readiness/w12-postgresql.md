# Gelombang 12 · PostgreSQL native pada staging

Gunakan hanya pada dua host Linux staging khusus dengan Docker lokal di `/var/run/docker.sock`. Jalankan dari checkout kandidat yang sama di masing-masing host. Contoh memakai nama proyek bawaan templat klaster. Jika staging memakai nama lain, masukkan nama aktual sesuai label proyek Docker Compose. Jangan mengganti nama proyek atau volume yang telah berjalan.

Di host primary jalankan

```sh
python3 scripts/check_native_postgres.py --role primary --project attendance-primary > primary.json
```

Di host secondary jalankan

```sh
python3 scripts/check_native_postgres.py --role secondary --project attendance-secondary > secondary.json
```

Setelah mengumpulkan kedua laporan pada mesin pengukuran, bandingkan sebelum mengirim beban.

```sh
python3 scripts/check_native_postgres.py --compare primary.json secondary.json
```

Hentikan pengukuran jika perintah keluar dengan kode tidak nol. Skrip mencocokkan CPU host Linux, daemon Docker lokal, image immutable yang digunakan kontainer sehat, dan target build PostgreSQL yang sedang berjalan. Arsitektur yang didukung adalah amd64 dan arm64. Pemeriksaan SQL lokal memakai socket Unix dengan autentikasi peer, transaksi baca saja dan batas waktu pernyataan lima detik. Tidak perlu DSN, kata sandi, atau keluaran konfigurasi Compose.

Probe memeriksa PostgreSQL 16, ekstensi PostGIS 3, peran recovery, SSL server, dan slot replikasi yang dikonfigurasi. Primary harus melihat pengirim WAL aktif lewat TLS untuk slot fisik yang sesuai. Secondary harus menerima WAL untuk slot tersebut dan replay tidak boleh dijeda. Perbandingan memerlukan versi PostgreSQL, PostGIS, arsitektur dan sidik jari identitas klaster yang sama di kedua laporan.

Ambil ulang laporan pada awal setiap percobaan. Laporan lokal tidak ditandatangani dan tidak membuktikan mesin fisik berbeda, tingkat keterlambatan WAL, validasi sertifikat klien, atau kesiapan promosi. Verifikasi itu serta failover tetap diuji terpisah. Jangan menggunakan laporan yang dibuat sebelum perubahan topologi.

## Verifikasi lokal

Dua belas tes metadata sintetis di `tests/test_native_postgres.py` dan Ruff lulus. Docker lokal melaporkan aarch64. Metadata image lokal `postgis/postgis:16-3.4` menyatakan arm64 tetapi biner PostgreSQL melaporkan x86_64. Image `postgis/postgis:16-3.5` terpasang sebagai amd64. Untuk pengujian terisolasi, image `attendance-capacity-postgis:16` dibuat dari postgres:16-bookworm dengan paket PostGIS. SELECT version() mengonfirmasi 16.16 aarch64 pada kedua database sementara. Temuan pada cache image tidak menggantikan probe runtime kedua host staging.
