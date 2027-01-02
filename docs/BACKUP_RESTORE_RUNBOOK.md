# Backup & restore runbook

This runbook covers the operational backup of PostgreSQL and the local evidence
volume. Treat backup files as sensitive: they contain employee and attendance
data. Restrict access, encrypt copies before off-host transfer, and never log
their contents.

## Production release gate

Keep the daily job disabled until retention, access, independent key custody and
the recovery destination have been approved. The legacy local job below writes
only partial coverage. Give it a separate state path. Never mount the archive
directories or encryption key into the API or monitor.

Prepare a frozen private export containing five regular files named `base`
(PostgreSQL daily physical backup), `wal` (required segment chain through the
current checkpoint), `database` (custom dump), `objects` (versioned evidence plus
metadata and hashes) and `config` (release configuration without secrets).
Preserve source timestamps. Keep continuous WAL archival, object replication
and configuration capture per release running independently. This verifier
does not collect inputs or prove their semantic completeness.

Provision two private 0700 mounts on different devices. Require one independent
off-host retention-locked store and test its access policy. Device numbers alone
cannot prove off-site isolation. Set DATABASE_BACKUP_DIR to a private writable
control directory, inject DATABASE_BACKUP_KEY from the vault, and provide
BACKUP_STATE_PATH in a dedicated state directory readable by the monitor and
API (default image UID 10001, file mode 0600). Run as the state owner.

```bash
python -m app.backups.verified_cycle /private/export /private/local /private/offsite
APP_ENV=production bash scripts/monitor_backup_age.sh
```

Only consume cycles with a verified marker after successful readback on both
mounts. Treat failures and missing state as incidents. Forward scheduler failures
to the independent on-call channel. Preserve partial directories for investigation
and keep the last verified copy. The age check uses the oldest data input.
A fresh file timestamp alone cannot establish WAL continuity or the recovery
point. Validate those by restoring to a separate instance. Exercise the local
synthetic procedure with `scripts/test-isolated.sh --recovery-drill`. For a real
incident follow ADR 0028, freeze writes, take Pre-Restore, reconcile the candidate
and obtain independent approval before switching. Never cut over on a mismatch.

## Legacy local backup contents

- PostgreSQL database: custom-format `pg_dump` (metadata + operational rows).
- Attendance evidence volume: `tar.gz` of `attendance_evidence_data`.
- State file: `backups/health.json`, written after each cycle and consumed by
  `GET /api/v1/admin/system-health`.

Object-store evidence (when `ATTENDANCE_EVIDENCE_STORAGE_BACKEND=s3`) must have
its own provider-side backup and lifecycle; these scripts do not replace it.

## Run a backup

```bash
bash scripts/backup_all.sh
bash scripts/monitor_backup_age.sh
```

`backup_all.sh` writes both artifacts under `./backups/` with `0600` permissions
and updates `health.json`. `monitor_backup_age.sh` exits non-zero when the last
cycle failed or is older than `BACKUP_MAX_AGE_HOURS` (default 26).

## Scheduling

Example crontab (daily 02:15 UTC, with age check at 03:15 UTC):

```cron
15 2 * * * cd /srv/smart-attendance && bash scripts/backup_all.sh >> /var/log/sa-backup.log 2>&1
15 3 * * * cd /srv/smart-attendance && bash scripts/monitor_backup_age.sh >> /var/log/sa-backup.log 2>&1
```

Set `BACKUP_ENGINE=podman` (default) or `docker` to match the host runtime.
Set `BACKUP_DIR` and `BACKUP_STATE_PATH` to a restricted, persistent location.

## Restore drill (non-destructive)

1. Verify the dump without touching the live database:
   ```bash
   bash scripts/verify_database_backup.sh ./backups/<dump-file>.dump
   ```
2. Restore into a separate database (never the live `attendance` DB):
   ```bash
   podman exec -T attendance-postgres pg_restore \
     -U attendance -d attendance_restore_check_<date> --clean --if-exists \
     < ./backups/<dump-file>.dump
   ```
3. Confirm the migration revision and representative rows in the restore-check
   database, then have the database operator drop it.
4. Restore the evidence volume into a scratch location and confirm referenced
   artifacts exist:
   ```bash
   mkdir -p /tmp/evidence-restore-check
   tar xzf ./backups/attendance-evidence-<timestamp>.tar.gz -C /tmp/evidence-restore-check
   ```
5. Record the date, operator, result, and any follow-up in the deployment log.

A successful dump is not a restore drill. Repeat this at the frequency required
by your RPO/RTO policy and after any storage or migration change.

## Backup & Restore di dashboard

Untuk satu host Docker Compose dengan PostgreSQL 16 dan database `attendance`.
Arsip dashboard mencakup struktur dan data semua organisasi. Tetap cadangkan
foto, dokumen, penyimpanan objek, kunci biometrik dan konfigurasi secara terpisah.
Skrip CLI di atas menghasilkan dump biasa dan memiliki siklus pemantauan sendiri.
Dashboard hanya menerima arsip terenkripsi yang dibuat dengan kunci instalasi ini.

### Aktivasi

1. Aktifkan `WEB_MFA_ENABLED=true`, konfigurasikan origin dan daftarkan passkey
   Super Admin sesuai [panduan akses](device-binding.md). Simpan satu kunci acak
   32 byte dalam Base64 sebagai `DATABASE_BACKUP_KEY` di secret manager dan
   injeksikan ke lingkungan Compose dan API melalui konfigurasi deployment.
   Gunakan kunci unik per instalasi. Jangan simpan di repositori atau folder backup.
2. Buat direktori privat `./backups/database` pada host sebelum menjalankan Compose.
   UID 10001 membutuhkan baca/tulis. Contoh Linux untuk direktori baru
   `sudo install -d -m 0700 -o 10001 -g 10001 ./backups/database`.
   Direktori harus mendukung penguncian file dan penggantian nama atomik.
3. Dalam jendela deployment, bangun ulang dan jalankan layanan Compose termasuk
   postgres, api, web dan database-backup. Pemeriksaan kesehatan postgres juga
   menulis kapasitas disk ke volume db_capacity. Worker perlu izin membuat
   database, mengunci tabel, memutus koneksi dan mengganti nama database.
   Jangan membuka port PostgreSQL ke internet.
4. Masuk ke **Pengaturan Sistem → Backup & Restore**, periksa status worker,
   buat **Backup Sekarang** dan uji unduh. Jadwal awal 02.00 WIB berjalan
   sekali sehari dan menyusul saat worker aktif setelah jam jadwal.
   Worker produksi menahan penghapusan otomatis arsip sampai pemilik menyetujui
   retensi dan petugas menetapkan `DATABASE_BACKUP_RETENTION_14D_APPROVED=true`
   di lingkungan worker. Jangan mengaktifkannya bila ada penahanan hukum,
   pengecualian, atau keputusan berbeda. Pantau kapasitas selama penundaan.
   Setelah aktif, siklus pertama dapat menghapus semua arsip lebih tua dari
   14 × 24 jam sejak pembuatan asli, termasuk Pre-Restore dan unggahan. Simpan salinan terenkripsi di lokasi terpisah untuk risiko
   kehilangan host. Audit disimpan di audit.jsonl di luar database, dengan
   50 aktivitas terakhir di dashboard. IP yang dicatat adalah peer API,
   yang dapat berupa alamat proxy. Lindungi dan arsipkan log secara terpisah.

### Pemulihan salinan kedua tanpa database aktif

Gunakan ruang kerja privat 0700 baru pada media pemulihan terenkripsi dan kunci
cadangan dalam lingkungan petugas. Pilih ID siklus dari catatan tepercaya.
Jangan menjalankan perintah di direktori layanan aktif.

```sh
python -m app.backups.recover_cycle "/private/offsite/$CYCLE_ID" /private/recovery/candidate
```

Perintah membaca penanda dan manifest terenkripsi, memverifikasi identitas,
waktu, ukuran, autentikasi dan hash setiap komponen. Direktori kandidat baru
muncul setelah seluruh isi lolos. Lima berkas keluaran berupa data terbuka
untuk pemulihan terisolasi. Batasi akses, validasi kesinambungan WAL dan bukti
dengan pembanding independen, lalu tangani data sementara sesuai kebijakan.
Tidak ada koneksi database, penggantian target ataupun pengalihan otomatis.

### Persetujuan peralihan produksi

Sebelum mengajukan pemulihan, tempatkan `CUTOVER_PUBLIC_KEY` dalam berkas privat
`storage/database-backup/.env.receipts` milik worker. Format kunci publik adalah
32 byte mentah Ed25519 dalam Base64. Kunci privat hanya dikuasai penjaga rilis
independen di luar host. Pisahkan kewenangan pengubahan konfigurasi dari
pemohon. Tanpa kunci publik yang valid worker produksi menolak pemulihan.

Setelah persetujuan dashboard, Pre-Restore dan rekonsiliasi, worker menutup
koneksi baru ke kandidat dan menulis `cutover.json` di direktori arsip. Selama
lima menit penulisan tetap terkunci. Penjaga rilis harus memeriksa identitas
pemohon, nama arsip dan kandidat, Pre-Restore, kasus luring, masa berlaku serta
hasil pembandingan dengan bukti terpisah. Bila setuju, tanda tangani byte asli
berkas tanpa mengubah format JSON di perangkat terpisah. Contoh dengan OpenSSL 3
untuk petugas berwenang menggunakan kunci privat yang sudah tersedia secara aman

```sh
openssl pkeyutl -sign -rawin -inkey "$APPROVER_KEY" -in cutover.json -out decision.sig
```

Kirim hanya tanda tangan biner 64 byte melalui saluran administrasi terbatas.
Publikasikan dengan penggantian nama atomik menjadi `cutover-<nonce>.sig` sesuai
permintaan yang sedang aktif. Worker menyimpan keputusan bertanda tangan dalam
`approved-<nonce>.json` dan mencatat audit. Tanda tangan salah, waktu habis
atau sesi pemohon kedaluwarsa menggagalkan peralihan. Jika menolak, jangan
menandatangani. Konfirmasi database sumber tetap aktif setelah pembersihan.
Jangan memakai ulang permintaan lama. Arsipkan bukti keputusan di luar host.

### Pemulihan dan kegagalan

Unduh cadangan tersendiri sebelum pemulihan. Gunakan arsip server atau unggah
.dump terenkripsi yang masih dalam retensi. Konfirmasi waktu arsip, lalu ketik
`RESTORE DATABASE`, masukkan kata sandi dan verifikasi passkey. Konfirmasi
awal berlaku tiga menit untuk satu sesi dan satu arsip. Sistem memeriksa ruang
host dan disk PostgreSQL, mengaktifkan pemeliharaan, mengunci penulisan dan
membuat Pre-Restore. Kegagalan tahap ini membatalkan pengalihan.

Pada produksi, worker rutin memakai akun attendance_backup dan tidak bisa
mengalihkan database. Siapkan operator sebelum mengonfirmasi di dashboard.
Dalam 120 detik sesudah konfirmasi akhir, jalankan perintah berikut dari
lingkungan [operasional produksi](PRODUCTION_DEPLOYMENT.md) menggunakan fungsi
attendance_compose yang sudah disiapkan. Bangun image pemulihan lebih dahulu
dari revisi yang disetujui. Jangan menyimpan kunci privat persetujuan pada host.

```sh
attendance_compose --profile restore run --rm --no-deps -T database-restore
```

Perintah memerlukan permintaan pemulihan aktif dan hanya menangani satu
pekerjaan. Worker memeriksa hasil di database sementara. Sebelum peralihan produksi, ikuti
[verifikasi transaksi mobile](mobile-receipts.md) untuk menyiapkan pembanding
replika dan memeriksa bukti di penyimpanan eksternal. Selisih transaksi terhadap
replika atau database aktif membatalkan peralihan. Perbedaan revisi migrasi, akun,
faktor autentikasi, penugasan peran atau relasi pengguna dengan karyawan
memerlukan rekonsiliasi operator di lingkungan terisolasi. Jangan melewati
pemeriksaan. Setelah pengalihan atomik, database lama dihapus dan Pre-Restore
tetap tersedia. Masuk kembali, periksa audit, data contoh dan bukti eksternal.
Tinjau pengecualian `restore_offline_review` untuk izin luring yang berbeda.
Jangan hapus antrean lokal perangkat. Bukti yang kehilangan izin harus
ditinjau manual dengan membandingkan Pre-Restore dan bukti perangkat.

Jika terputus, jalankan kembali worker menggunakan folder dan kunci yang sama.
Worker menyelesaikan pembersihan sebelum membuka akses dan tidak menjalankan
ulang pemulihan yang terputus. Jika API gagal mulai karena koneksi database
dinonaktifkan saat pengalihan, setelah memastikan postgres aktif, jalankan
`attendance_compose --profile restore run --rm --no-deps -T database-restore`
untuk menyelesaikan pembersihan maintenance yang terputus. Perintah tersebut
hanya untuk kondisi maintenance yang sudah diverifikasi oleh operator.
Periksa status dan audit sebelum membuka layanan. Jangan menghapus berkas
maintenance atau database sementara secara manual saat proses berjalan.

### Pemulihan kunci

Simpan salinan kunci terproteksi di lokasi terpisah dengan akses operator
terbatas. Jika host rusak, pulihkan versi kunci asli dari secret manager ke
lingkungan pemulihan terisolasi, lalu verifikasi salinan arsip dengan kunci
tersebut sebelum mengaktifkan layanan. Kunci baru tidak dapat membuka arsip
lama. Pertahankan kunci lama selama masih ada arsip yang memerlukannya.
Jika seluruh salinan kunci hilang, arsip tidak dapat dipulihkan.

## Latihan T20 dengan pemulihan titik waktu

Jalankan setiap bulan dan setelah perubahan besar pada migrasi, penyimpanan,
model akses atau proses pencadangan. Jadwalkan juga latihan lintas host.
Simpan hanya hasil agregat dan identitas revisi. Jangan unggah data pegawai,
dump, WAL, URL berisi kredensial atau kunci ke tiket.

Dari akar proyek gunakan Python proyek, Docker lokal dan image yang sudah
tersedia `postgis/postgis:16-3.5` serta `redis:7.4-alpine`.

```sh
scripts/test-isolated.sh tests/test_database_backups.py tests/test_photo_backups.py
scripts/test-isolated.sh --recovery-drill
```

Untuk menguji pemulihan kelima komponen melalui dua mount tmpfs berbeda,
gunakan `scripts/test-isolated.sh --recovery-copy-drill` dengan image lokal
`smart-attendance-api:latest` yang dipercaya. Kode cadangan disalin dari revisi
kerja. Image menyediakan interpreter dan dependensi. Dua mount pada satu mesin
belum membuktikan retensi terkunci atau kelangsungan layanan saat host hilang.

Skrip membuat sumber sementara dengan penanda khusus dan replika fisik.
Arsip terenkripsi disimpan di kontainer tanpa jaringan. Kandidat PostgreSQL
dan Redis dipublikasikan hanya ke loopback dengan port acak. Semua kontainer
uji dibersihkan saat proses selesai. Gunakan mode ini untuk data sintetis saja.

1. Siapkan cadangan logis dan fisik sebelum transaksi terakhir. Simpan foto
   sintetis terenkripsi, tulis peristiwa, tanda terima, referensi bukti dan
   audit. Tunggu replika menyimpan dan menerapkan transaksi.
2. Buat titik pemulihan bernama, sisipkan penanda setelah titik itu dan
   arsipkan segmen WAL. Latihan kecil ini memakai satu segmen tambahan.
   Penerapan nyata wajib mengarsipkan seluruh rangkaian WAL secara kontinu.
3. Mulai jam gangguan. Bekukan penulisan dan simpan Pre-Restore. Pastikan
   kandidat lama gagal rekonsiliasi dan arsip foto rusak ditolak.
4. Pulihkan salinan fisik dan putar ulang WAL sampai titik bernama pada
   instans baru. Pastikan transaksi terakhir ada dan penanda sesudahnya
   tidak ikut dipulihkan. Pada kandidat sintetis, ubah status akun, hasil
   batch dan hash bukti satu per satu dalam savepoint terpisah. Setiap
   selisih harus menggagalkan rekonsiliasi meski jumlah baris tetap sama.
   Batalkan tiap perubahan sebelum membandingkan dengan replika dan sumber
   terkunci. Verifikasi versi token meningkat dan sesi lama dicabut.
5. Cocokkan organisasi, karyawan, nomor bukti, ID peristiwa, tanda terima,
   masa berlaku, audit dan isi berkas. Uji objek hilang dan penggantian
   berukuran sama. Pastikan SHA-256 cocok dan gambar dapat dibaca.
6. Bangun kembali replika kandidat. Uji kesiapan API dengan PostgreSQL dan
   Redis dan login akun sintetis. Jeda replay hanya pada replika baru di
   kontainer uji. Majukan WAL kandidat dan pastikan pembacaan batch mendapat
   HTTP 503 dengan kode `receipt_pending`. Lanjutkan replay dan periksa
   batch yang sama menjadi terbaca dengan status `pending_review`. Uji
   pengiriman ulang SOS identik dan perubahan isi. Verifikasi audit eksternal
   sebelum menghentikan jam.

Hasil sah membutuhkan kode keluar nol dan satu baris `T20_RESULT` dengan
`passed=true`. Ukur RPO dari transaksi terakhir yang dapat dibuktikan pulih
hingga simulasi gangguan. Ukur RTO dari awal gangguan sampai layanan serta
integritas lulus. Gunakan jam monoton. Batasnya 900 dan 7200 detik. Selisih
bukti, duplikasi, kegagalan autentikasi atau pemeriksaan yang terlewat
menggagalkan latihan meskipun waktu masih memenuhi target.

### Verifikasi operasi lintas host

DBA dan SRE memeriksa cadangan penuh harian, kesinambungan WAL, umur titik
pemulihan terakhir, replikasi dan salinan otomatis foto yang mengikuti
retensi dan penahanan. Simpan kunci terpisah. Rekam bukti pemulihan kunci,
akses terbatas dan alarm bila rantai WAL terputus. Ikuti [aturan transaksi
mobile](mobile-receipts.md) dan [pemisahan akses foto](adr/0027-cadangan-foto-operasional.md).

Gunakan host pemulihan berbeda dan ukuran data representatif. Isolasi
jaringan dari layanan aktif. Uji pemulihan ketika host sumber tidak tersedia
menggunakan arsip luar host dan sumber transaksi independen. Verifikasi
seluruh objek yang masih wajib disimpan, otorisasi negatif lintas organisasi,
akses aplikasi melalui jalur jaringan, pekerja latar belakang dan audit.
Hitung waktu pengadaan host, pengambilan arsip serta kunci, rekonsiliasi dan
verifikasi pengguna dalam RTO. Jangan alihkan server aktif saat latihan.
Jika belum ada pembanding tepercaya atau ditemukan selisih, hentikan proses,
pertahankan bukti dan eskalasikan ke DBA serta pemilik data.
