# Replika fisik untuk penerimaan transaksi

Gunakan dua host produksi terpisah. Ikuti [prosedur produksi](PRODUCTION_DEPLOYMENT.md)
untuk host utama. Replika memuat seluruh data organisasi. Batasi shell,
akses Docker dan penyimpanan terenkripsi pada kedua host kepada DBA. Jangan
menggunakan dump, volume atau kredensial pengembangan. Gunakan PostGIS 16-3.4
pada arsitektur yang sama untuk kedua host. Verifikasi image dan revisi yang
disetujui sebelum menjalankan perintah.

## Persiapan jaringan

- Gunakan alamat IPv4 privat tetap di jaringan antarhost terlindungi. Isikan
  `PRIMARY_BIND_IP` dan `REPLICA_BIND_IP` identik di kedua berkas lingkungan.
  Setiap host harus memiliki alamatnya sendiri. Pasang sertifikat server dengan
  SAN IP masing-masing dan simpan CA tepercaya pihak lain. Sinkronkan jam.
- Izinkan TCP 5432 ke primary hanya dari IP replika dan ke replika hanya dari
  IP primary. Terapkan ACL pada jaringan serta firewall yang memfilter port
  terpublikasi Docker. Pastikan alamat sumber setelah NAT sesuai. Tolak akses
  internet dan host lain. Uji akses negatif dari jaringan yang tidak diizinkan.
- Bridge `ATTENDANCE_DB_CIDR` pada primary memakai /24 privat, default
  `172.29.137.0/24`. Hindari benturan dengan jaringan Docker, VPN dan host.
  Hanya aplikasi internal pada bridge ini yang dapat memakai SCRAM tanpa
  TLS. Replikasi dan pembacaan lintas host mewajibkan TLS. Koneksi socket
  lokal membutuhkan akun OS postgres dengan peer mapping ke attendance.
  Batasi anggota jaringan ini. Jangan pernah mengekspos Docker socket.

## Rahasia dan pemeriksaan

Berkas lingkungan harus privat, mode 0600. Gunakan satu nilai literal
`NAMA=nilai` per baris tanpa ekspansi, komentar di akhir baris atau duplikat.
Gunakan direktori absolut 0700 terpisah di luar repositori untuk setiap host.

1. Pada primary, tetapkan `APP_ENV=production`, kedua alamat, nama slot
   `RECEIPT_STANDBY` dan `PRIMARY_SECRET_DIR` berisi `server.crt`,
   `server.key` mode 0600 dan `standby-ca.crt`. Pastikan UID 10001 dalam
   worker pemulihan dapat membaca berkas CA yang dipasang read-only.
   Siapkan `ATTENDANCE_REPLICA_PASSWORD` bersama kata sandi per peran
   melalui pengelola rahasia. Gunakan 32–128 karakter URL-safe acak.
2. Pada host kedua, berkas lingkungannya hanya memerlukan
   `APP_ENV=production`, kedua alamat, slot yang sama dan
   `REPLICA_SECRET_DIR`. Direktori ini berisi `server.crt`, `server.key` mode
   0600, `primary-ca.crt` dan `replica.pass` mode 0600. Berkas terakhir hanya
   berisi kata sandi replikasi satu baris. Jangan menyalin rahasia utama
   lain. Kredensial koneksi WAL dibaca dari tmpfs di dalam kontainer.
3. Ikuti [runbook cadangan](BACKUP_RESTORE_RUNBOOK.md). Di primary,
   `storage/database-backup/.env` hanya memuat `DATABASE_BACKUP_KEY` dan
   bila disahkan `DATABASE_BACKUP_RETENTION_14D_APPROVED`.
   `storage/database-backup/.env.receipts` hanya memuat `CUTOVER_PUBLIC_KEY`
   dan `RECEIPT_STANDBY_DSN`. Bentuk DSN berikut adalah pola. Ganti penanda
   di pengelola rahasia dengan kata sandi attendance_backup dan IP replika.

   ```text
   postgresql://attendance_backup:<password>@<replica-ip>:5432/attendance?sslmode=verify-full&sslrootcert=/run/standby-ca.crt
   ```

4. Atur `MONITOR_TLS_HOST` sama dengan hostname URL aplikasi,
   `ALERT_RECEIVER` di host HTTPS independen dan `ALERT_TOKEN_FILE`
   sebagai jalur absolut ke berkas privat mode 0600 berisi token ASCII
   minimal 32 karakter, terbaca UID relay. Periksa kepemilikan dari kontainer.
   Pasang berkas status dari siklus terverifikasi di
   `backups/health/health.json` mode 0600 terbaca UID monitor.
   Pastikan penerima mengirim ACK, gangguan dan pemulihan sampai ke petugas.

## Urutan untuk instalasi baru

Jalankan pemeriksaan primary dan inisialisasi yang disetujui sesuai
[prosedur produksi](PRODUCTION_DEPLOYMENT.md). Inisialisasi membuat slot fisik
sebelum replika dimulai. Segera jalankan langkah berikut pada host kedua
dari salinan terverifikasi, dengan `REPLICA_ENV` menunjuk jalur absolut
berkas lingkungan. Periksa konteks Docker lokal terlebih dahulu.

```sh
python3 scripts/check_receipt_stack.py replica --env-file "$REPLICA_ENV" &&
env -i HOME="$HOME" PATH="$PATH" docker --context default compose \
  --env-file "$REPLICA_ENV" -f docker-compose.replica.yml \
  up -d --wait --wait-timeout 900
```

Salinan pertama menggunakan pg_basebackup pada volume replika baru. Bila
penyalinan berhenti atau sinyal standby hilang, skrip menolak menimpa data
lama. Isolasi volume terdampak untuk diperiksa DBA. Jangan mempromosikan
replika oleh skrip. Periksa status streaming dan replay pada posisi transaksi
terakhir di primary, baca pembanding dari host utama dan uji akses lintas
organisasi sebelum menerima lalu lintas. Pastikan API `/health/ready`
berhasil dan verifikasi [kontrak transaksi](mobile-receipts.md).
Status sehat lokal replika belum membuktikan replay pada posisi terbaru.

Periksa kapasitas dan umur WAL setiap menit. Opsi primary membatasi
`max_slot_wal_keep_size` pada 4 GB saat checkpoint. Ukur ulang kapasitas sesuai
laju WAL. Jika slot tertinggal hingga WAL tak tersedia, hentikan rilis,
jaga sumber utama dan lakukan reseed melalui prosedur DBA pada volume baru.
Jangan menghapus slot secara otomatis. Uji cadangan di luar host, rotasi
sertifikat dan pemulihan terisolasi sebelum rilis. Replikasi turut
meneruskan kesalahan data dan tidak menggantikan arsip WAL kontinu.
