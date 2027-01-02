# Smart Attendance di dua host AlmaLinux 9

Khusus instalasi baru dengan Docker rootful tanpa user namespace, Python 3.11, Git, OpenSSL 3+, SSH, dan akses ke repo serta submodule mobile. Server primary 192.168.20.2 dan replica 192.168.20.3. Keduanya memakai akun khusus attendance-deploy UID 10001 agar file mode 0600 dapat dibaca operator dan proses container UID 10001. Grup docker setara root. Jangan gunakan UID milik akun lain.

## 1. Siapkan kedua host

Batasi SSH ke administrator dan TCP 5432 dua arah hanya antar-IP kedua host termasuk pada forwarding Docker dan firewall jaringan. Verifikasi penolakan dari host ketiga. Pastikan subnet 172.29.137.0/24 kosong. Arahkan DNS domain ke primary melalui IP publik atau NAT dan siapkan 80/443 untuk Caddy. Tahan trafik pengguna sampai verifikasi selesai. Pastikan waktu sinkron, penyimpanan terenkripsi, SELinux aktif dan kebijakan bind mount sesuai. Siapkan penyimpanan backup dan penerima alert HTTPS terpisah terlebih dahulu.

## 2. Buat paket di workstation tepercaya

Ekstrak arsip, masuk ke folder alma. Simpan hasil di luar repo dan folder sinkronisasi. Ubah domain dan kedua email contoh jika perlu. Isi ALERT_RECEIVER dengan endpoint HTTPS independen, CUTOVER_PUBLIC_KEY dengan public key Ed25519 mentah 32 byte dalam Base64 dari penanggung jawab pemulihan, APPROVED_REVISION dengan 40 karakter SHA yang disetujui dan cocok dengan artifact CI. Jangan gunakan nilai dummy. Gunakan satu nilai literal per baris tanpa tanda kutip.

```bash
umask 077
cp setup.env.example setup.env
nano setup.env
python3.11 generate.py setup.env "$HOME/attendance-private"
```

Generator membuat production.env, replica.env, kedua env backup, replica.pass, alert.token dan sertifikat IP SAN 365 hari. CA khusus dibuat sekali dan private key CA sementara dihapus. Jadwalkan rotasi terkoordinasi sebelum kedaluwarsa atau gunakan PKI internal. Simpan kunci dan password di vault. Daftarkan isi primary/alert.token ke receiver secara aman. Jangan mengirim rahasia ke chat, Git atau log. Jika pembuatan gagal, jangan gunakan paket parsial.

Salin artifact ci-receipt.json dari CI terpercaya ke folder $HOME/attendance-private/primary/ sebelum transfer. Verifikasi asal dan SHA secara independen. Ganti admin dengan akun SSH sudo. Periksa fingerprint SSH kedua host.

```bash
ssh admin@192.168.20.2 'mkdir -m 700 attendance-stage'
ssh admin@192.168.20.3 'mkdir -m 700 attendance-stage'
scp -r setup.sh install.sh "$HOME/attendance-private/primary" admin@192.168.20.2:attendance-stage/
scp -r setup.sh install.sh "$HOME/attendance-private/replica" admin@192.168.20.3:attendance-stage/
```

## 3. Pasang dan validasi

Pada 192.168.20.2 jalankan

```bash
cd ~/attendance-stage
sudo bash install.sh primary
sudo -iu attendance-deploy /usr/local/bin/attendance-setup prepare
```

Pada 192.168.20.3 jalankan

```bash
cd ~/attendance-stage
sudo bash install.sh replica
sudo -iu attendance-deploy /usr/local/bin/attendance-setup prepare
```

prepare mengunduh https://github.com/saras008/attendee.git pada SHA pilihan dan submodule. Jika repo privat, siapkan akses Git HTTPS read-only untuk attendance-deploy. Jangan masukkan token dalam URL. Setelah verifikasi, bersihkan salinan staging secara aman. Konfigurasi terpasang di /etc/smart-attendance dan backup env disalin ke /srv/smart-attendance/storage/database-backup. Jika mengubah env backup, jaga kedua salinan identik. Jalankan ulang prepare untuk memeriksa. Jangan mencetak docker compose config ke terminal.

Jika Docker menggunakan SELinux, periksa docker info dan kebijakan akses container untuk direktori TLS per host, alert.token, docker/receipt.sh, docker/caddy/Caddyfile, models, storage/apk-trust, backups/database dan backups/health sesuai mount pada revisi tersebut. Gunakan semanage fcontext dan restorecon untuk path spesifik yang perlu label container_file_t. Jangan melabeli seluruh /etc atau menonaktifkan SELinux.

## 4. Startup berurutan

Buka sesi di masing-masing server dengan sudo -iu attendance-deploy. Jalankan perintah satu per satu. Hentikan jika ada kegagalan.

1. Di primary jalankan `/usr/local/bin/attendance-setup initialize` sekali setelah kedua prepare lolos dan replica siap. Ini membuat volume, migrasi, akun dan slot. Jangan ulangi jika gagal sebagian. Periksa volume dan log tanpa menghapus data.
2. Segera di replica jalankan `/usr/local/bin/attendance-setup up`. Ini menjalankan docker compose up -d --wait dengan timeout 900 detik. Periksa streaming dan replay transaksi terbaru sesuai docs/production-replica.md. Pantau penggunaan WAL dan disk.
3. Di primary siapkan arsip WAL kontinu dan backup base, wal, database, objects, config di dua media termasuk off-site. Lakukan verifikasi dan uji pemulihan terisolasi sesuai docs/BACKUP_RESTORE_RUNBOOK.md. Verifier harus menghasilkan /srv/smart-attendance/backups/health/health.json mode 0600 UID 10001. Jangan membuat status manual. Skrip ini tidak menyediakan infrastruktur backup eksternal, receiver atau persetujuan CI.
4. Di primary jalankan `/usr/local/bin/attendance-setup up`. Script release proyek memvalidasi artifact dan backup, build, menjalankan docker compose up --no-build -d --wait dan memeriksa /health/ready.
5. Di kedua host jalankan `/usr/local/bin/attendance-setup status`. Di primary jalankan `curl -fsSI "$(cat /etc/smart-attendance/origin)/login"`. Verifikasi TLS dari luar, alert, MFA, ganti password bootstrap, uji isolasi tenant dan ikuti docs/PRODUCTION_HARDENING.md sebelum membuka akses. Biometrik dan selfie tetap nonaktif secara default.

Pemeriksaan ulang tanpa startup menggunakan `/usr/local/bin/attendance-setup check`. Untuk pengujian lokal tanpa database gunakan `python3.11 test_offline.py /path/ke/checkout`. Jangan menjalankan compose default atau down -v pada production.
