# Deployment manual Smart Attendance

Gunakan mode ini untuk primary 192.168.20.2 dan standby 192.168.20.3 tanpa GitHub Actions atau ci-receipt.json. Gunakan [panduan production](PRODUCTION_DEPLOYMENT.md) untuk konfigurasi, TLS, backup, dan persiapan kedua host. Domain di bawah adalah contoh. Tidak ada perubahan format production.env atau replica.env.

## 1. Siapkan revisi dan kepercayaan

Masukkan perubahan mode manual ke commit main yang ditinjau. Gunakan checkout bersih dan SHA lengkap yang sama pada VM uji dan kedua server. Jangan menambal checkout production secara langsung. Git remote internal atau salinan Git lokal dengan riwayat lengkap dan submodule mobile juga bisa dipakai.

Pada komputer pemberi persetujuan, buat satu kunci rilis terpisah dari kunci login, database dan cutover. Gunakan passphrase. Perintah penandatanganan memerlukan OpenSSH dengan dukungan ssh-keygen -Y.

```bash
ssh-keygen -t ed25519 -f "$HOME/.ssh/attendance-release" -C attendance-release
ssh-keygen -lf "$HOME/.ssh/attendance-release.pub"
```

Kirim hanya file .pub ke admin Server 1. Cocokkan fingerprint melalui kanal terpisah. Pada Server 1 jalankan sebagai root dari direktori yang berisi file .pub, sekali saat provisioning. Perintah ini membuat daftar pemberi persetujuan awal. Bila sudah ada, tinjau isinya dan kelola rotasi secara terpisah.

```bash
ssh-keygen -lf attendance-release.pub
install -d -o root -g root -m 755 /etc/attendance-release
( set -eC
  printf 'attendance-release %s\n' "$(cat attendance-release.pub)" > /etc/attendance-release/allowed_signers
  chmod 644 /etc/attendance-release/allowed_signers
)
```

## 2. Uji pada VM Linux sekali pakai

Jangan gunakan server production, mesin development, atau jaringan dengan akses database nyata. VM perlu Docker lokal default dengan daemon kosong, Git, Python 3.14, Node 22, Flutter 3.50.1, Java dan Android SDK, OpenSSL, OpenSSH, Compose dan dependensi sistem Chromium. Gunakan user non-root dengan akses Docker. Sediakan akses registry paket dan image. Jangan pasang kredensial produksi maupun kunci penandatanganan. Gunakan clone baru main tanpa .env, cache, atau perubahan lokal. Siapkan riwayat lengkap termasuk commit baseline rollback. Pasang virtual environment di luar checkout.

```bash
git submodule update --init --recursive
python3.14 -m venv "$HOME/attendance-venv"
source "$HOME/attendance-venv/bin/activate"
python -m pip install -r requirements.txt -r requirements-dev.txt
export SHA='GANTI_DENGAN_40_KARAKTER_SHA_YANG_DISETUJUI'
export ORIGIN='https://attendance.griyaresikmandiri.com'
python -B scripts/manual_verify.py --disposable-vm --approved-revision "$SHA" \
  --expected-origin "$ORIGIN" --output "$HOME/manual-approval"
```

Skrip memeriksa backend dengan PostGIS sementara, frontend, mobile, dependensi, pemulihan dan staging. Kegagalan menghentikan proses. Ulangi pada VM baru setelah memperbaiki masalah. Simpan log privat dan hasil manual-approval di luar checkout. File lama tidak ditimpa. Jangan menjalankan manual-suite.sh secara terpisah.

## 3. Tinjau dan tanda tangani

Pemberi persetujuan harus memeriksa asal VM, hasil keenam tahap, SHA main dan mobile serta domain melalui catatan rilis independen. Server memverifikasi tanda tangan atas pernyataan pemberi persetujuan. Server tidak dapat membuktikan sendiri bahwa VM benar-benar menjalankan pengujian. Jangan membuat isi persetujuan dengan tangan. Tanda tangan dapat digunakan kembali untuk revisi dan origin yang sama hingga kunci dicabut. Ulangi verifikasi untuk setiap revisi baru.

Pada komputer pemberi persetujuan di direktori berisi hasil VM jalankan

```bash
cat manual-approval
ssh-keygen -Y sign -f "$HOME/.ssh/attendance-release" -n attendance-production-v1 manual-approval
```

Transfer hanya manual-approval.sig ke Server 1. Sebagai root pasang file dari direktori transfer.

```bash
install -m 600 -o attendance-deploy -g attendance-deploy manual-approval.sig /etc/smart-attendance/manual-approval.sig
```

## 4. Validasi dan initialize di Server 1

Login sebagai attendance-deploy. Gunakan nilai SHA dari catatan rilis. Ganti domain sesuai origin yang disetujui. Jalankan dalam Bash.

```bash
cd /srv/smart-attendance
SHA='GANTI_DENGAN_40_KARAKTER_SHA_YANG_DISETUJUI'
ORIGIN='https://attendance.griyaresikmandiri.com'
approval=(--env-file /etc/smart-attendance/production.env
          --expected-origin "$ORIGIN" --approved-revision "$SHA"
          --manual-signature /etc/smart-attendance/manual-approval.sig)
python3.11 scripts/production_compose.py check "${approval[@]}"
```

Check memverifikasi konfigurasi dan tanda tangan tanpa memulai layanan. Untuk instalasi baru saja, setelah kedua host siap dan validasi berhasil, jalankan sekali

```bash
python3.11 scripts/production_compose.py initialize "${approval[@]}"
```

Pada upgrade lewati initialize. Bila gagal sebagian, periksa volume dan log sebelum melanjutkan. Jangan hapus volume.

## 5. Jalankan standby dan verifikasi backup

Segera setelah initialize jalankan di Server 2 sebagai attendance-deploy dari checkout yang sama.

```bash
cd /srv/smart-attendance
REPLICA_ENV=/etc/smart-attendance/replica.env
python3.11 scripts/check_receipt_stack.py replica --env-file "$REPLICA_ENV" &&
env -i HOME="$HOME" PATH="$PATH" docker --context default compose \
  --env-file "$REPLICA_ENV" -f docker-compose.replica.yml up -d --wait --wait-timeout 900
```

Periksa [streaming dan replay](production-replica.md), arsip WAL kontinu dan [backup serta latihan pemulihan](BACKUP_RESTORE_RUNBOOK.md). Verifier harus menghasilkan backups/health/health.json yang masih berlaku untuk base, wal, database, objects dan config. Jangan menyalin hasil pengujian VM sebagai status backup production.

## 6. Release di Server 1

Kembali ke sesi Bash Server 1 pada langkah 4. Jika berganti sesi, ulangi definisi variabel dan check pada langkah 4.

```bash
python3.11 scripts/production_compose.py release "${approval[@]}"
```

Release memeriksa ulang tanda tangan, backup, konfigurasi dan volume, lalu menjalankan Compose dan health readiness API. Tahan akses publik sampai TLS, replay, alert dan isolasi tenant lolos pemeriksaan. Jika sebelumnya memasang wrapper AlmaLinux, perbarui wrapper dari ops/alma/setup.sh dan gunakan opsi --manual setelah check, initialize atau up pada primary. Wrapper membaca revision dan origin dari /etc/smart-attendance. Jalur CLI langsung di atas tidak memerlukan wrapper. Jangan gabungkan --manual-signature dengan --ci-receipt.
