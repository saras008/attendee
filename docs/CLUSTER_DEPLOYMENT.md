# Dashboard dua server di belakang load balancer

Untuk Tencent CLB dengan sertifikat manual pada masing-masing Nginx, ikuti [konfigurasi Nginx cluster](CLUSTER_NGINX.md). Panduan tersebut menggantikan pengaturan HAProxy, port web dan probe di bawah.

Untuk instalasi **baru** di dua mesin Linux dengan Docker Engine dan Compose v2 modern atau v5. Gunakan satu container API per mesin. Compose menjalankan dua proses Uvicorn per container secara bawaan. Pilih peran melalui templat .env di akar checkout. Tanpa templat cluster, Compose bawaan menjalankan lingkungan pengembangan.

| Layanan | Primary | Secondary |
|---|---|---|
| Web dan API | aktif | aktif |
| PostgreSQL 16 | semua transaksi | standby fisik |
| Redis 7.4 | semua klien aplikasi | replika asinkron |
| Migrasi, bootstrap, pekerja, monitor dan arsip DB | satu salinan | tidak dijalankan |

**Batas ketersediaan.** Tidak ada promosi otomatis. Putusnya standby PostgreSQL dapat membuat kedua probe gagal karena konfirmasi transaksi membutuhkan replay. Jika status API primary hilang selama 10 detik, secondary juga menolak trafik. Siapkan jalur absensi dan SOS alternatif sebelum aktivasi. Kedua mesin boleh berspesifikasi sama, namun kapasitas primary perlu diuji dengan seluruh beban pekerja.

Gunakan [contoh HAProxy](../docker/haproxy/cluster.cfg) dan [panduan peralihan](CLUSTER_FAILOVER.md) untuk latihan staging dan pemulihan terkontrol.

## Prasyarat di luar Compose

- Gunakan dua IP privat statis, waktu tersinkron, volume persisten, jaringan privat terlindungi, dan subnet Docker /24 yang tidak tumpang tindih dengan jaringan host, VPN atau layanan lain. Server harus melihat IP privat asli rekannya. Izinkan TCP 5432 dan 6379 pada primary hanya dari secondary. Hanya LB boleh menuju TCP 3000 di kedua mesin. Verifikasi aturan pada jalur port Docker dari mesin ketiga. Tutup akses publik langsung.
- LB menangani HTTPS dan HSTS. Pertahankan Host publik dan setel ulang X-Forwarded-Host, X-Forwarded-Proto=https dan X-Forwarded-For dari sumber tepercaya. Lindungi segmen HTTP privat LB ke web dengan jaringan terenkripsi. Arahkan dashboard dan BFF ke port 3000. Arahkan prefiks /api/backend/admin/database-backups, /api/backend/admin/system-health dan /api/backend/reports/governance hanya ke primary. API 8000 tetap internal. Ingress langsung aplikasi seluler /api/v1 memerlukan gateway tersendiri.
- Siapkan bucket privat S3 kompatibel melalui HTTPS, kredensial terbatas ke prefiks, CA khusus cluster, dan pasangan sertifikat serta kunci PEM tanpa frasa sandi berbeda untuk setiap mesin. SAN harus mencakup IP privat masing-masing. Tambahkan DNS:redis dan DNS:postgres pada primary. Jangan simpan kunci CA di server.
- Siapkan pemantauan luar host, penerusan peringatan dan cadangan terenkripsi di lokasi terpisah. Volume archives hanya lokal. Latih pemulihan dan verifikasi bukti kesehatan backup terpisah. Lihat [pemulihan](BACKUP_RESTORE_RUNBOOK.md) dan [syarat rilis](PRODUCTION_HARDENING.md). Prosedur restore khusus instalasi lama tidak otomatis memilih volume cluster.
- Jika sudah ada data, tahan trafik dan susun migrasi DB serta objek lama dengan uji restore dan rekonsiliasi. Nama proyek baru membuat volume baru. Jangan menjalankan instalasi kosong sebagai pengganti migrasi.

## Checkout dan konfigurasi

Gunakan commit main yang sudah disetujui dan tersedia di remote pada kedua host. Salin hanya templat untuk peran mesin tersebut. Jalankan dari akun deployment dengan akses Docker lokal dan tanpa variabel shell yang menimpa .env.

```sh
git clone --branch main <URL_REPOSITORI> smart-attendance
cd smart-attendance
git checkout --detach <SHA_DISETUJUI>
umask 077
# Server pertama
cp docker/cluster-primary.env.example .env
# Di server kedua gunakan baris berikut sebagai pengganti perintah cp di atas
# cp docker/cluster-secondary.env.example .env
chmod 600 .env
```

Isi semua nilai kosong. Pertahankan COMPOSE_FILE, COMPOSE_PROJECT_NAME dan CLUSTER_NODE sesuai templat. Jangan mengubah nama proyek setelah volume dibuat. Jangan menyimpan rahasia di Git, mengirim hasil docker compose config ke log, atau memberi akses Docker ke pihak yang tidak berwenang.

- CLUSTER_RELEASE adalah SHA penuh 40 karakter. CI_RECEIPT_B64 berasal dari artefak ci-receipt.json tepercaya untuk SHA yang sama. Gunakan `base64 -w 0 < ci-receipt.json` di Linux dari lokasi privat di luar checkout. Ulangi enkode satu baris untuk sertifikat, kunci dan CA. Base64 tidak mengenkripsi data.
- Samakan semua variabel bersama kecuali identitas peran, berkas Compose, nama proyek, sertifikat dan kunci per mesin. APP_URL serta endpoint S3 berupa origin HTTPS tanpa path atau garis miring akhir. Gunakan nilai satu baris dengan tanda petik tunggal untuk nilai literal yang memuat dolar atau pagar.
- Gunakan `openssl rand -hex 32` secara terpisah untuk setiap PASSWORD, SECRET_KEY dan DEVICE_WEB_BFF_KEY. Untuk STORAGE_SECRET_KEY serta DATABASE_BACKUP_KEY gunakan masing-masing `openssl rand -base64 32`. Simpan kunci pemulihan secara terpisah. Jangan menyalin kredensial khusus primary ke secondary. Perubahan .env saja tidak merotasi kata sandi administrator DB yang sudah ada.
- Fitur biometrik, bukti foto dan persetujuan penghapusan arsip 14 hari tidak aktif secara bawaan. Jangan aktifkan tanpa pengesahan kebijakan. Profil penyimpanan aktif di DB didahulukan atas konfigurasi S3 dari .env.

## Anggaran koneksi dan proses

Untuk dua host 32 vCPU, RAM 128 GB dan NVMe 1 TB per host, ikuti [profil kapasitas dan urutan upgrade](CLUSTER_32CPU.md).

Kedua templat cluster standar memakai nilai berikut. Pilih nilai yang sama pada kedua host. Pengaturan berlaku pada container API setelah dibuat ulang.

```dotenv
API_WORKERS=2
DB_POOL_SIZE=8
DB_MAX_OVERFLOW=0
DB_POOL_TIMEOUT_SECONDS=30
DB_POOL_PING_IDLE_MS=0
DB_RECEIPT_POOL_SIZE=2
```

Pertahankan `DB_POOL_PING_IDLE_MS=0` untuk memeriksa koneksi sebelum digunakan. Nilai 1–1000 ms untuk [uji terkontrol](PERFORMANCE_TESTING.md) mengurangi ping jaringan pada pool HTTP asyncpg. Jika socket terputus tanpa terdeteksi selama interval ini, operasi pertama bisa gagal. Aplikasi tidak mengulang transaksi secara otomatis. Kembalikan nilai ke 0 dan buat ulang kontainer API jika galat meningkat.

Setiap proses memiliki pool permintaan dan pool konfirmasi terpisah. Anggaran per host adalah `API_WORKERS × (DB_POOL_SIZE + DB_MAX_OVERFLOW + DB_RECEIPT_POOL_SIZE)`. Preflight standar menerima 1–4 proses dengan batas total 32 koneksi API per host. Nilai bawaan mengizinkan 20 per host, 40 gabungan menuju primary. Pekerja dan monitor memiliki anggaran tambahan hingga sembilan. Verifikasi max_connections aktual dan sisakan kapasitas untuk admin, migrasi, replikasi, backup, serta pergantian proses. Batas preflight mengasumsikan PostgreSQL menyediakan 100 koneksi. Jangan menaikkan pool berdasarkan jumlah pengguna saja.

Semua proses API primary berbagi volume ops_state lokal. Satu proses memegang flock pada api-periodic.lock untuk menjalankan tugas berkala dan menerbitkan heartbeat. Proses lain mencoba mengambil alih setiap detik jika kunci dilepas. Jangan menghapus berkas kunci saat API aktif. Secondary tidak menjalankan tugas berkala ini. Kunci tidak mengisolasi dua mesin primary. Prosedur fencing tetap berlaku. Gunakan satu proses API pada deployment lama tanpa CLUSTER_NODE.

Setiap proses API memiliki hingga 20 koneksi Redis umum dan dua koneksi pemeliharaan yang dibuka sesuai kebutuhan. Ukur semua proses karena metrik aplikasi di memori bersifat per proses. Uji probe LB di bawah beban melalui [prosedur performa](PERFORMANCE_TESTING.md) sebelum membuka trafik. Probe DB ikut memakai pool permintaan dan dapat gagal saat jenuh.

## Jalankan dan verifikasi

Jalankan perintah yang sama pada primary lalu secondary. Tunggu primary menyelesaikan grants. Web primary dapat berstatus tidak sehat sampai standby menyusul.

```sh
docker compose up -d --build
```

Preflight terisolasi membaca checkout secara read-only sebelum inisialisasi DB. Ia membandingkan commit, gitlink mobile dan enam hasil CI. Pemeriksaan ini tidak memverifikasi tanda tangan penerbit atau memberikan persetujuan rilis. Pastikan sumber checkout dan artefak tepercaya sebelum build. Preflight tidak berjalan ulang saat daemon memulai kembali container lama.

1. Jalankan `docker compose ps -a`. Preflight dan tugas satu kali di primary harus keluar dengan kode 0. Periksa layanan lain termasuk pekerja, kedua replika, dan log privat bila gagal. Jangan hapus volume atau direktori replica.creating saat penyalinan gagal.
2. Dari jaringan LB, periksa `GET /api/health/lb` ke masing-masing IP port 3000 setiap 5 detik dengan timeout 5 detik. Hanya 200 boleh menerima trafik. Batasi probe ke LB. Uji penolakan saat koneksi standby terputus di staging.
3. Uji login, MFA, refresh dan pencabutan sesi secara bergantian antarhost. Uji unggah, baca dan hapus objek sintetis lintas host. Probe hanya memeriksa konfigurasi penyimpanan. Uji beban, penerimaan SOS, latensi replay, ruang WAL, pemulihan, dan penerimaan peringatan oleh operator.
4. Buka trafik hanya setelah semua pemeriksaan rilis dan persetujuan terpenuhi. Sebelum pembaruan, keluarkan kedua node dari LB, tunggu trafik selesai, buat cadangan terverifikasi dan periksa kompatibilitas migrasi. Hindari mencampur revisi. Jangan menjalankan down -v.

Saat primary gagal, isolasi sepenuhnya sebelum mempertimbangkan promosi. Verifikasi posisi WAL dan potensi kehilangan perubahan Redis bersama DBA. Mengganti templat .env dapat memilih volume kosong. Jangan menyalakan dua primary. Pulihkan satu primary, bangun ulang standby dan ulangi verifikasi sebelum mengalihkan trafik.

### Cache agregat dashboard

`DASHBOARD_CACHE_TTL_SECONDS=0` menonaktifkan cache secara bawaan di kedua host. Nilai 1–5 hanya untuk lingkup agregat harian yang diizinkan dan dapat menunda tampilan koreksi selama interval tersebut. Samakan nilai di kedua host. Sebelum mengaktifkan, periksa kebijakan kesegaran data, kapasitas Redis, isolasi organisasi dan penanganan gangguan Redis di staging. Untuk menonaktifkan, kembalikan ke nol dan buat ulang API di kedua host. Lihat [prosedur benchmark](PERFORMANCE_TESTING.md).

### Pengalihan koneksi HAProxy

Contoh backend dashboard memakai satu percobaan koneksi tambahan melalui `retry-on conn-failure` dan `option redispatch` ketika koneksi ke web gagal sebelum pengiriman. Respons 5xx dan kegagalan sesudah pengiriman tidak diputar ulang. Backend local_operations tetap khusus primary dan memakai nol retry. Verifikasi konfigurasi aktual melalui [prosedur pengujian](PERFORMANCE_TESTING.md) sebelum mengubah load balancer. Perubahan ini tidak mengalihkan peran penulis PostgreSQL.
