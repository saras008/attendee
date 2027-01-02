# Smart Attendance di AlmaLinux sebagai root

Gunakan bagian 1 sampai 3 untuk server yang sudah memiliki konfigurasi. Python 3.11, Git, OpenSSL, Docker Engine 25+ rootful tanpa user namespace dan Compose 2.24.4+ harus tersedia. Skrip tidak memerlukan akun deployment tambahan. Jangan menjalankan generator pada konfigurasi lama. Rotasi kredensial yang pernah terpapar sebelum go-live sesuai prosedur aplikasi dan pertahankan akses ke data terenkripsi.

## 1. Siapkan kedua host

Batasi SSH ke administrator dan TCP 5432 dua arah hanya antar-IP kedua host termasuk pada forwarding Docker dan firewall jaringan. Verifikasi penolakan dari host ketiga. Pastikan subnet 172.29.137.0/24 kosong. Arahkan DNS domain ke primary melalui IP publik atau NAT dan siapkan 80/443 untuk Caddy. Tahan trafik pengguna sampai verifikasi selesai. Pastikan waktu sinkron, penyimpanan terenkripsi, SELinux aktif dan kebijakan bind mount sesuai. Siapkan penyimpanan backup dan penerima alert HTTPS terpisah terlebih dahulu.

Jika Docker menggunakan SELinux, periksa docker info dan kebijakan akses container untuk direktori TLS per host, alert.token, docker/receipt.sh, docker/caddy/Caddyfile, models, storage/apk-trust, backups/database dan backups/health sesuai mount pada revisi tersebut. Gunakan semanage fcontext dan restorecon untuk path spesifik yang perlu label container_file_t. Jangan melabeli seluruh /etc atau menonaktifkan SELinux.

## 2. Pasang dengan konfigurasi yang sudah ada

Gunakan paket attendee-alma-root.tar.gz dari komputer administrator. Periksa fingerprint SSH dan kirim arsip melalui akses SSH yang sudah tersedia. Jangan membuka login root SSH baru. Jika transfer menggunakan akun lain, pindahkan arsip yang sudah diperiksa ke /root sebagai root.

Di masing-masing server jalankan sebagai root

```bash
cd /root
mkdir -p attendance-root
tar -xzf attendee-alma-root.tar.gz -C attendance-root
cd attendance-root/alma
```

Server 1, 192.168.20.2

```bash
bash install.sh primary --existing && /usr/local/bin/attendance-setup prepare
```

Server 2, 192.168.20.3

```bash
bash install.sh replica --existing && /usr/local/bin/attendance-setup prepare
```

Installer mengganti /usr/local/bin/attendance-setup. Simpan salinan sebelumnya bila pernah dimodifikasi. Mode --existing memakai checkout Git HTTPS https://github.com/saras008/attendee.git di /srv/smart-attendance dan file di /etc/smart-attendance milik root. Checkout harus bersih dan tepercaya. Mode ini tidak menjalankan git pull, generate.py, migrasi atau startup. Jangan ekstrak paket di dalam checkout.

Primary membaca production.env, primary/{server.key,server.crt,standby-ca.crt}, alert.token dan storage/database-backup/{.env,.env.receipts} yang sudah ada di checkout. Replica membaca replica.env dan replica/{server.key,server.crt,primary-ca.crt,replica.pass}. Jangan menyalin isi env ke terminal. Nilai origin bawaan adalah https://attendance.griyaresikmandiri.com. Jika ada, file /etc/smart-attendance/origin dan /etc/smart-attendance/revision digunakan sebagai acuan independen.

prepare pada primary mengatur pemilik alert.token, direktori backups/database, backups/health dan health.json bila tersedia ke UID/GID 10001 untuk bind mount. File privat memakai mode 0600 dan direktori backup 0700. Sertifikat CA publik standby-ca.crt memakai mode 0644. Tidak ada chown rekursif. Proses aplikasi tetap memakai UID container 10001. Periksa pemetaan UID, ACL dan izin akses storage sebelum menjalankan. Pastikan tidak ada user lokal tak tepercaya dengan UID 10001. Jalankan check untuk validasi tanpa perubahan permission.

## Opsional sebelum initialize pertama — ganti semua nilai acak production.env

Hanya untuk instalasi kosong tanpa database, data terenkripsi, atau backup yang harus dipulihkan. Jalankan sekali pada primary setelah verifikasi fingerprint SSH Server 2 dan sebelum initialize. Skrip memerlukan SSH root yang sudah terotorisasi ke 192.168.20.3 untuk opsi sinkronisasi. Jangan mengaktifkan login root baru demi langkah ini. Skrip memeriksa volume dan kontainer lokal, tetapi tidak dapat mendeteksi data yang disimpan di luar host.

```bash
attendance-setup randomize --new-install --sync-replica
```

Atau jalankan file mandiri dari direktori paket dengan `python3.11 -I randomize.py --new-install --sync-replica`. Skrip memakai sumber acak OS untuk 11 nilai hex dan satu STORAGE_SECRET_KEY Base64, masing-masing 32 byte. Password backup disamakan dengan DSN di storage/database-backup/.env.receipts. Public key cutover, DATABASE_BACKUP_KEY, token monitoring, TLS, alamat, komentar dan fitur tidak diganti. File asli disimpan privat di /etc/smart-attendance/before-randomize dan replica/replica.pass.before-randomize. Simpan kredensial baru di vault. Jangan mencetak isi file ke terminal bersama.

Jika SSH tidak tersedia, opsi --new-install saja mengubah primary. Samakan replica.pass melalui vault sebelum initialize. Jika penulisan ke replica gagal setelah primary berhasil, ulangi hanya `attendance-setup randomize --sync-replica`. Perubahan lintas host tidak atomik. Jika validasi lokal gagal, kedua file primary dipulihkan. Jangan menghapus penanda atau mengulang pembuatan secret setelah initialize.

## 3. Startup berurutan

Unduh ci-receipt.json yang sesuai dari workflow ci untuk commit main yang sudah ditinjau. Verifikasi asalnya dan pasang di /etc/smart-attendance/ci-receipt.json pada primary dengan mode 0600. Isi SHA dengan commit yang disetujui pada kedua host. Jangan menyetujui HEAD secara otomatis.

```bash
SHA='GANTI_DENGAN_SHA_LENGKAP_40_KARAKTER'
git -C /srv/smart-attendance rev-parse HEAD
/usr/local/bin/attendance-setup check --revision "$SHA"
/usr/local/bin/attendance-setup status
```

Jika database pernah diinisialisasi, lewati initialize. Jika status volume belum jelas, periksa docker volume ls dan riwayat instalasi. Jangan membuat volume pengganti untuk data lama. Bila instalasi sudah berjalan, hentikan di check dan status sampai jadwal upgrade disetujui.

Gunakan Bash sebagai root di kedua server. Jalankan perintah satu per satu. Hentikan jika ada kegagalan.

1. Di primary jalankan `/usr/local/bin/attendance-setup initialize --revision "$SHA"` sekali setelah kedua prepare lolos dan replica siap. Ini membuat volume, migrasi, akun dan slot. Jangan ulangi jika gagal sebagian. Periksa volume dan log tanpa menghapus data.
2. Segera di replica jalankan `/usr/local/bin/attendance-setup up --revision "$SHA"`. Ini menjalankan docker compose up -d --wait dengan timeout 900 detik. Periksa streaming dan replay transaksi terbaru sesuai docs/production-replica.md. Pantau penggunaan WAL dan disk.
3. Di primary siapkan arsip WAL kontinu dan backup base, wal, database, objects, config di dua media termasuk off-site. Lakukan verifikasi dan uji pemulihan terisolasi sesuai docs/BACKUP_RESTORE_RUNBOOK.md. Verifier harus menghasilkan /srv/smart-attendance/backups/health/health.json mode 0600 UID 10001. Jangan membuat status manual. Skrip ini tidak menyediakan infrastruktur backup eksternal, receiver atau persetujuan CI.
4. Di primary jalankan `/usr/local/bin/attendance-setup up --revision "$SHA"`. Script release proyek memvalidasi artifact dan backup, build, menjalankan docker compose up --no-build -d --wait dan memeriksa /health/ready.
5. Di kedua host jalankan `/usr/local/bin/attendance-setup status`. Di primary jalankan `curl -fsSI https://attendance.griyaresikmandiri.com/login`. Verifikasi TLS dari luar, alert, MFA, ganti password bootstrap, uji isolasi tenant dan ikuti docs/PRODUCTION_HARDENING.md sebelum membuka akses. Biometrik dan selfie tetap nonaktif secara default.

Pemeriksaan ulang tanpa startup menggunakan `/usr/local/bin/attendance-setup check`. Untuk pengujian lokal tanpa database gunakan `python3.11 test_offline.py /path/ke/checkout`. Jangan menjalankan compose default atau down -v pada production.

## Lampiran untuk instalasi kosong saja

Ekstrak arsip, masuk ke folder alma. Simpan hasil di luar repo dan folder sinkronisasi. Ubah domain dan kedua email contoh jika perlu. Isi ALERT_RECEIVER dengan endpoint HTTPS independen, CUTOVER_PUBLIC_KEY dengan public key Ed25519 mentah 32 byte dalam Base64 dari penanggung jawab pemulihan, APPROVED_REVISION dengan 40 karakter SHA yang disetujui dan cocok dengan artifact CI. Jangan gunakan nilai dummy. Gunakan satu nilai literal per baris tanpa tanda kutip.

```bash
umask 077
cp setup.env.example setup.env
nano setup.env
python3.11 generate.py setup.env "$HOME/attendance-private"
```

Generator membuat production.env, replica.env, kedua env backup, replica.pass, alert.token dan sertifikat IP SAN 365 hari. CA khusus dibuat sekali dan private key CA sementara dihapus. Jadwalkan rotasi terkoordinasi sebelum kedaluwarsa atau gunakan PKI internal. Simpan kunci dan password di vault. Daftarkan isi primary/alert.token ke receiver secara aman. Jangan mengirim rahasia ke chat, Git atau log. Jika pembuatan gagal, jangan gunakan paket parsial.

Salin artifact ci-receipt.json dari CI terpercaya ke folder $HOME/attendance-private/primary/ sebelum transfer. Verifikasi asal dan SHA secara independen. Ganti admin dengan akun transfer SSH Anda. Periksa fingerprint SSH kedua host.

```bash
ssh admin@192.168.20.2 'mkdir -m 700 attendance-stage'
ssh admin@192.168.20.3 'mkdir -m 700 attendance-stage'
scp -r setup.sh install.sh randomize.py "$HOME/attendance-private/primary" admin@192.168.20.2:attendance-stage/
scp -r setup.sh install.sh "$HOME/attendance-private/replica" admin@192.168.20.3:attendance-stage/
```

Login sebagai root dan jalankan bash install.sh primary atau bash install.sh replica dari folder staging yang sesuai, lalu /usr/local/bin/attendance-setup prepare. Tanpa --existing, installer hanya menerima direktori tujuan yang belum ada. Pastikan revision, origin dan kredensial ada di dalam paket. Prepare untuk instalasi baru mengunduh checkout dan submodule sesuai SHA, lalu memasang salinan awal file env backup. Lanjutkan ke bagian 3.
