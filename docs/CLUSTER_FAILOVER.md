# Pengalihan dua server dan latihan pemulihan

Gunakan [instalasi cluster](CLUSTER_DEPLOYMENT.md) untuk startup normal. Peran aplikasi dan data berbeda. HAProxy mengalihkan trafik web otomatis selama backend tujuan sehat. Promosi penyimpanan memerlukan keputusan operator. Gangguan jaringan antarmesin saja tidak membuktikan bahwa penulis lama telah berhenti.

## Konfigurasi sebelum insiden

- Pada LB eksternal pasang [konfigurasi HAProxy 3.2](../docker/haproxy/cluster.cfg) atau padanannya. Tetapkan PUBLIC_HOST tanpa skema, PRIMARY_BIND_IP dan REPLICA_BIND_IP. Sediakan rantai TLS dan private key publik sebagai satu PEM read-only di /run/secrets/dashboard.pem. Arahkan 443 publik ke 8443. Validasi konfigurasi dengan haproxy -c. Lindungi jalur privat menuju web dan pastikan LB sendiri memiliki redundansi.
- Gunakan sertifikat berbeda untuk tiap server dengan SAN IP sendiri dan DNS redis serta postgres agar masing-masing siap menjadi primary. Pertahankan CA yang sama. Siapkan akses kredensial primary melalui penyimpanan rahasia terpisah.
- Catat identitas DB, timeline, WAL dan offset Redis di luar host. Siapkan persetujuan pemulihan, batas kehilangan data dan durasi gangguan, kendali daya independen, snapshot volume, backup luar host, jalur absensi dan SOS pengganti. Uji restore sebelum membuka trafik.
- Periksa monitor dari jaringan LB. Putus web primary masih dapat dilayani secondary selama API primary menerbitkan heartbeat. Jika heartbeat kedaluwarsa atau replay standby PostgreSQL gagal, kedua target dapat mengembalikan 503. Jangan mengganti probe dengan liveness untuk memaksa trafik.
- Sebelum latihan, jalankan rilis ini di kedua host dan verifikasi replikasi. Gunakan akun deployment yang sama, konteks Docker lokal default, shell tanpa override Compose dan .env mode 600. Gunakan Python 3.11+ untuk pemeriksaan operator.

## Urutan promosi saat primary A tidak dapat dipulihkan

1. Keluarkan kedua host dari LB. Tunggu permintaan berjalan selesai. Hentikan web dan API di B dengan `docker compose stop web api`. Hentikan semua penulis di A jika dapat dijangkau. Ambil posisi terakhir setelah penulisan berhenti. Isolasi A secara independen termasuk pencegahan restart. Catat bukti isolasi dan siapa yang menyetujuinya. Bila isolasi tidak dapat dipastikan, hentikan prosedur.
2. Di B, pertahankan .env secondary. Siapkan kandidat privat di luar checkout dari templat primary. Pertahankan COMPOSE_PROJECT_NAME milik B, commit, kunci bersama dan sertifikat B. Tukar IP sehingga B menjadi PRIMARY_BIND_IP dan A menjadi REPLICA_BIND_IP. Ambil rahasia khusus primary dari penyimpanan yang telah diverifikasi. Isi tiga variabel berikut sesuai volume aktual B. Contoh nama ini untuk proyek bawaan.

   ```dotenv
   COMPOSE_FILE=docker-compose.cluster.yml:docker-compose.cluster-primary.yml:docker-compose.cluster-promoted.yml
   PROMOTED_POSTGRES_VOLUME=attendance-secondary_postgres_data
   PROMOTED_REDIS_VOLUME=attendance-secondary_redis_data
   ```

   Jalankan `python3 scripts/check_cluster_promotion.py /lokasi-privat/primary.env`. Pemeriksa membandingkan konfigurasi lama, kandidat, revisi, volume dan container lokal yang masih berjalan. Pemeriksa tidak membuktikan isolasi A, validitas kredensial admin atau posisi transaksi terakhir. Bila gagal, jangan beralih.
3. Ikuti [pemeriksaan PostgreSQL](../.scratch/dashboard-produksi/readiness/w6-db.md) dan [checkpoint Redis](../.scratch/dashboard-produksi/readiness/w6-redis.md). Bandingkan ID sistem, timeline, LSN, ID replikasi dan offset dengan bukti luar host. Minta keputusan DBA atas selisih atau data yang tidak diketahui. Amankan snapshot. Hentikan Redis B secara bersih setelah checkpoint dan periksa kode keluar. Jangan memulai ulang Redis sebelum promosi. Bukti Redis berlaku 15 menit.
4. Sesudah persetujuan jalankan perintah berikut di B dengan nilai hasil verifikasi. Ganti seluruh penanda sudut. Periksa hasil promoted dan hentikan PostgreSQL secara bersih.

   ```sh
   docker compose exec -T postgres sh /opt/receipt.sh promote FENCED-<IP_A> <ID> <TIMELINE> <LSN>
   docker compose stop -t 120 postgres
   ```

   Jalankan promosi Redis offline sesuai [langkah Redis 3](../.scratch/dashboard-produksi/readiness/w6-redis.md) dalam subshell khusus agar IP lama tidak menimpa .env baru. Promosi kedua layanan tidak atomik. Jika salah satu gagal, biarkan trafik tertutup, pertahankan isolasi, dan periksa kedua volume dengan DBA. Jangan mengulang secara buta atau mengedit penanda.
5. Setelah keduanya berhasil, simpan konfigurasi lama di luar checkout. Pasang kandidat sebagai .env mode 600. Pastikan tidak ada variabel shell lama. Perbarui firewall agar hanya replika baru dapat mencapai B pada 5432 dan 6379. Jalankan `docker compose up -d --build` pada B. Tunggu grants selesai. Arsip lokal, bukti monitor, dan berkas pemeliharaan A tidak ikut direplikasi. Rekonsiliasi status pemeliharaan, antrean serta cadangan secara terpisah sebelum melanjutkan.
6. Bangun ulang A pada mesin bersih atau pengganti dengan IP A. Pastikan instalasi lama tetap offline dan tidak bisa restart. Gunakan templat secondary dengan IP baru sesuai B, nama proyek baru, serta volume baru kosong. Simpan volume A lama di luar layanan. Jalankan `docker compose up -d --build`. Periksa streaming, slot, replay, sinkronisasi Redis, worker tunggal, sertifikat dan status kedua API.
7. Perbarui pemetaan IP di LB. Uji kedua probe, MFA dan sesi lintas host, unggah serta baca S3, pembatasan permintaan, absensi dan SOS sintetis, pencadangan serta penerimaan peringatan. Rekonsiliasi transaksi yang belum dikonfirmasi. Buka kembali trafik bertahap setelah persetujuan. Bila pengujian gagal, pertahankan isolasi dan gunakan prosedur pemulihan dari backup terverifikasi. Jangan menghidupkan kembali primary lama sebagai jalan pintas.

## Latihan lokal

Gunakan host Docker uji dengan OpenSSL, Compose dan image PostGIS 16-3.4 serta Redis 7.4. Jalankan dari akar repositori.

```sh
python3 -m scripts.drill_receipt_tls --cluster
sh scripts/test-cluster-redis.sh
python3 -m scripts.drill_cluster_failover
sh scripts/test-cluster-lb.sh
```

Latihan gabungan mengambil definisi layanan data dari Compose, memakai jaringan internal dan volume sementara tersendiri. PostgreSQL dan Redis setiap node berbagi alamat jaringan simulasi. Latihan memeriksa data sebelum dan sesudah promosi dan replikasi balik. Latihan LB memakai handler probe web dengan API sintetis. Keduanya tidak mengukur durasi keputusan operator atau kesiapan seluruh stack aplikasi. Catat waktu pemulihan dan kehilangan data aktual di staging dua mesin sebelum menetapkan target layanan.
