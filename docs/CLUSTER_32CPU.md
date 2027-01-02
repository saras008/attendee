# Dua host Linux dengan 32 vCPU, RAM 128 GB dan NVMe 1 TB per host

Profil ini untuk validasi staging di belakang load balancer. Ikuti [panduan cluster](CLUSTER_DEPLOYMENT.md) untuk jaringan privat, sertifikat, kredensial, replikasi, pencadangan dan prosedur promosi. Kedua API memakai satu primary yang menerima penulisan.

## Siapkan kedua host

Jalankan dari direktori proyek dengan akses ke Docker lokal dan filesystem Docker.

```sh
python3 -m scripts.check_cluster_capacity
```

Kode keluar 2 meminta peninjauan jika Docker melihat kurang dari 32 CPU atau 120 GiB RAM, filesystem di bawah 900 GiB, ruang kosong di bawah 20%, atau NVMe belum terkonfirmasi. Verifikasi perangkat dan partisi volume aktual dengan penyedia, termasuk IOPS dan latensi tulis. Pemeriksaan ini hanya membaca metadata. NVMe 1 TB desimal menyediakan sekitar 931 GiB sebelum partisi. Pantau pertumbuhan data, WAL, AOF, log, dan image build. Simpan foto di object storage dan salinan backup di luar kedua host.

Mulai dari templat masing-masing host. Ganti baris berikut di kedua berkas `.env` dan pertahankan nama proyek serta identitas host masing-masing.

```dotenv
API_WORKERS=8
DB_POOL_SIZE=4
DB_MAX_OVERFLOW=0
DB_RECEIPT_POOL_SIZE=1
DB_POOL_TIMEOUT_SECONDS=30
DB_POOL_PING_IDLE_MS=0
DASHBOARD_CACHE_TTL_SECONDS=0
```

Gunakan baris berikut di primary.

```dotenv
COMPOSE_FILE=docker-compose.cluster.yml:docker-compose.cluster-primary.yml:docker-compose.cluster-32cpu128gb.yml:docker-compose.cluster-32cpu128gb-primary.yml
```

Gunakan baris berikut di secondary.

```dotenv
COMPOSE_FILE=docker-compose.cluster.yml:docker-compose.cluster-secondary.yml:docker-compose.cluster-32cpu128gb.yml
```

Pertahankan overlay Nginx bila digunakan. Profil kapasitas dipasang oleh Compose. Untuk menguji PgBouncer tambahkan `:docker-compose.cluster-pgbouncer.yml` di akhir kedua baris COMPOSE_FILE dan isi `PGBOUNCER_TLS_CERT_B64` serta `PGBOUNCER_TLS_KEY_B64` per host. Gunakan sertifikat dengan SAN DNS `pgbouncer` dari CA database. Sertifikat PostgreSQL harus berlaku untuk nama lokal `postgres` dan IP privat yang dipakai setelah promosi. Jangan buka port pool ke publik.

## Anggaran per host

| Layanan | Batas vCPU | Batas GiB |
|---|---:|---:|
| PostgreSQL | 12 | 48 |
| API | 10 | 24 |
| Redis | 2 | 14 |
| Web | 2 | 8 |
| Pekerja, monitor dan backup di primary | 3,75 | 12,5 |
| PgBouncer opsional | 0,75 | 1 |

Dengan pooler, total batas primary 30,5 vCPU dan 107,5 GiB, secondary 26,75 vCPU dan 95 GiB. Batas ini tidak mencadangkan sumber daya. Sisakan ruang untuk OS, Nginx, migrasi dan build. Hindari build serentak saat beban puncak.

Delapan proses API memakai hingga 32 koneksi HTTP ke database dan 8 koneksi konfirmasi per host. Dua host memakai hingga 80 slot dari 160, ditambah hingga 9 untuk pekerja dan monitor. Sisakan slot lain untuk operasi, replikasi dan pergantian proses. PgBouncer memakai mode transaksi hanya untuk SQL permintaan API, maksimum 32 koneksi backend per host. Konfirmasi, migrasi dan pekerja tetap langsung. Kuras pool lama sebelum mengganti rute.

PostgreSQL memakai shared_buffers 16 GiB, effective_cache_size 28 GiB sebagai estimasi, work_mem 4 MiB per operasi dan target max_wal_size 8 GiB. Pantau file sementara dan lag replika. Redis memakai maxmemory 6 GiB dengan noeviction, AOF dan ruang untuk penulisan ulang. Pantau rejected writes dan memori saat fork. Untuk eksperimen cache agregat, ubah TTL menjadi 2 detik di kedua host dan buat ulang Redis dan API secara bergiliran. TTL 0 menutup akses kunci cache dashboard.

## Urutan perubahan

Periksa konfigurasi tanpa mencetak rahasia sebelum menjalankan Compose di setiap host.

```sh
docker compose config --quiet
docker compose up -d --build
docker compose ps
```

- **Instalasi baru** jalankan primary lebih dulu. Tunggu sehat, lalu jalankan secondary. Verifikasi streaming PostgreSQL dan Redis sebelum memasukkan kedua API ke load balancer.
- **Cluster aktif** jadwalkan pemeliharaan dan periksa backup. Pertahankan anggaran API lama dan rute langsung saat menaikkan kapasitas database. Naikkan standby dahulu, pastikan streaming pulih, lalu primary. Verifikasi max_connections 160 pada keduanya sebelum menaikkan worker secara bergiliran. Uji PgBouncer terpisah setelah baseline langsung.
- **Promosi** ikuti prosedur isolasi primary lama dan overlay promosi pada panduan cluster. Pertahankan overlay kapasitas bersama, tambahkan overlay kapasitas primary, pertahankan mode pool dan ingress. Periksa ulang volume dan tujuan koneksi.
- **Rollback** kembalikan kedua API ke nilai standar dan kuras PgBouncer jika aktif. Pastikan penggunaan Redis muat dalam 384 MiB sebelum menurunkan batasnya. Turunkan max_connections pada primary dahulu, tunggu checkpoint dan replay pada standby, lalu turunkan standby. Pertahankan volume dan nama proyek.

Sebelum rilis, jalankan [pengujian beban](PERFORMANCE_TESTING.md) dari mesin ketiga melalui TLS pada 100 hingga 1.000 concurrent. Bandingkan akses langsung dan PgBouncer. Ukur p95 per jalur, galat, antrean pool, CPU, memori dan I/O saat normal dan failover. Target p95 ≤ 1 detik dan nol galat masih memerlukan bukti dari dua host nyata.
