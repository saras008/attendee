# Setup produksi dari hasil clone

Gunakan [skrip setup](../scripts/setup_production.py) pada dua host Linux terpisah dengan Python 3.11+, OpenSSL, Git, Docker Engine dan Compose v2.24.4+ yang mendukung `!override`. Ikuti [pemeriksaan produksi](PRODUCTION_DEPLOYMENT.md) dan [prosedur replika](production-replica.md). Gunakan checkout bersih dengan revisi yang sudah disetujui, termasuk submodule mobile. Jalankan dari root proyek pada kedua server dengan akun deployment yang memiliki akses Docker.

Untuk instalasi lama, pertahankan environment, volume, kunci dan slot yang ada. Lewati `new-primary`, `new-replica` dan `initialize`. Jika memakai Caddy, hentikan proxy lama sebelum rilis agar port tersedia. Siapkan waktu henti selama penerbitan sertifikat baru.

## 1. Persiapan instalasi baru di kedua server

Arahkan DNS domain aplikasi ke primary. Buka TCP 80 dan 443 di primary. Batasi TCP 5432 hanya untuk IP privat server pasangan, termasuk di firewall Docker. Skrip memakai primary `192.168.20.2` dan replika `192.168.20.3` secara bawaan. Untuk jaringan lain, berikan `--primary-ip` dan `--replica-ip` pada kedua perintah setup. Ganti domain contoh sesuai DNS Anda. Pastikan subnet Docker 172.29.137.0/24 tidak bertabrakan.

```bash
python3 --version
docker --context default compose version
git status --short
sudo install -d -m 700 -o "$(id -u)" -g "$(id -g)" /etc/smart-attendance
```

## 2. Primary

Gunakan kunci publik Ed25519 mentah 32 byte dalam Base64 dari pemberi persetujuan pemulihan. Simpan kunci privat di luar kedua host. Gunakan alamat penerima alarm HTTPS independen tanpa token pada URL.

```bash
read -r -p 'Kunci publik cutover Base64: ' CUTOVER_PUBLIC_KEY
python3 scripts/setup_production.py new-primary \
  --domain absensi.perusahaan.id --admin-email admin@perusahaan.id \
  --acme-email ops@perusahaan.id --alert-receiver https://alarm.perusahaan.id/notify \
  --cutover-public-key "$CUTOVER_PUBLIC_KEY"
sudo install -d -m 700 -o 10001 -g 10001 backups/database backups/health
```

Simpan salinan terenkripsi `/etc/smart-attendance/production.env`, `storage/database-backup/.env` dan `storage/database-backup/.env.receipts` di pengelola rahasia. Kata sandi login awal ada di `BOOTSTRAP_ADMIN_PASSWORD`. Jangan masukkan file tersebut ke Git.

Pasang sertifikat PostgreSQL dengan SAN IP privat primary di `/etc/smart-attendance/primary/server.crt`, kunci `server.key` mode 0600 dan CA replika `standby-ca.crt`. Pasang token penerima alarm di `/etc/smart-attendance/alert.token` mode 0600, minimal 32 karakter ASCII tanpa spasi. Pastikan UID 10001 dapat membacanya di kontainer dan akun deployment dapat menjalankan pemeriksaan file privat. Gunakan akun deployment UID 10001 atau jalankan pemeriksaan dengan akses yang sesuai. Certbot hanya menangani sertifikat HTTPS publik.

```bash
python3 scripts/setup_production.py check
```

## 3. Siapkan replika sebelum inisialisasi primary

```bash
python3 scripts/setup_production.py new-replica
```

Di `/etc/smart-attendance/replica/` pasang `server.crt` dengan SAN IP replika, `server.key`, `primary-ca.crt` dan `replica.pass`. Gunakan mode 0600. Transfer hanya nilai `ATTENDANCE_REPLICA_PASSWORD` dari pengelola rahasia ke `replica.pass` sebagai satu baris.

```bash
python3 scripts/setup_production.py check-replica
```

## 4. Inisialisasi primary lalu segera mulai replika

Pada primary, gunakan SHA lengkap dari persetujuan rilis dan artefak CI terverifikasi untuk revisi yang sama. Jalankan hanya pada volume baru. Perintah ini membuat database, menjalankan migrasi dan membuat slot replikasi.

```bash
read -r -p 'SHA rilis yang disetujui: ' APPROVED_REVISION
RECEIPT=/private/review/ci-receipt.json
ORIGIN=https://absensi.perusahaan.id
python3 scripts/setup_production.py initialize --expected-origin "$ORIGIN" \
  --approved-revision "$APPROVED_REVISION" --ci-receipt "$RECEIPT"
```

Setelah berhasil, jalankan pada replika dan pantau kapasitas WAL di primary.

```bash
python3 scripts/setup_production.py start-replica
```

## 5. Rilis di primary

Verifikasi streaming dan replay transaksi terbaru. Aktifkan arsip WAL, lakukan [backup dan uji pemulihan](BACKUP_RESTORE_RUNBOOK.md). Verifikator harus menghasilkan `backups/health/health.json` yang masih berlaku. Kembali ke sesi shell primary pada langkah 4.

```bash
python3 scripts/setup_production.py release --expected-origin "$ORIGIN" \
  --approved-revision "$APPROVED_REVISION" --ci-receipt "$RECEIPT"
curl -fsSI "$ORIGIN/login"
```

Periksa HSTS dan login sebelum membuka trafik pengguna. Jika HTTPS gagal, periksa DNS, port 80, dan log kontainer Nginx serta Certbot. Jangan menghapus volume atau mengulang inisialisasi untuk memperbaiki kegagalan rilis.
