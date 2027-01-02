# Performance testing

Run the load probe only against a disposable staging database and with a
dedicated test account. It uses `httpx` (already an API dependency) and does not
write test records.

```bash
export LOAD_TEST_EMAIL='staging@example.test'
export LOAD_TEST_PASSWORD='<staging password>'
export LOAD_TEST_BASE_URL='https://staging.example.com/api/v1'

python scripts/load_test.py --duration 60 --concurrency 10 \
  --p95-max-ms 1000 --error-rate-max 1.0
```

The script logs in, then repeatedly calls dashboard, system health,
announcements, and client portal overview concurrently. It prints p50/p95/p99
and error rate, and exits non-zero when the configured thresholds are exceeded.

Suggested production gates:

- p95 < 1000 ms for authenticated reads under expected peak concurrency
- error rate < 1% (excluding expected 403 for roles without client access — use
  an account with the permissions you intend to measure)

For deeper analysis, capture API metrics from `GET /api/v1/health/metrics`,
database slow queries, and the structured `X-Request-ID` logs.

The API also publishes indexes for retention and monitoring queries through
migration `0026_performance_indexes`.

## Disposable mixed-workload regression

Run `scripts/test-isolated.sh tests/test_mixed_capacity.py -s` with a local
PostGIS 16-3.5 image. The launcher creates its own database, verifies its
disposable marker and never takes a staging password. The scenario uses 500
registered employees, eight active writers and one client contract at one
location. Three bursts include dashboard, portal and full CSV reads alongside
signed offline sync, online attendance, storage failures and idempotent replay.

The `MIXED_CAPACITY` result reports request p95 and the SQL statement count
and cumulative cursor latency per read. Cursor times include waits for the
local driver and event loop. They exclude connection setup, ORM conversion,
response serialization and queueing before dispatch. Timing is measured on
the test NullPool. Review actual pool wait times and PostgreSQL query plans
on a representative isolated staging host before tuning indexes, pool size
or partitions. Do not infer capacity from three reads per route. Compare a
candidate to a baseline using identical hardware, seeded workload, background
traffic and network conditions. Keep parameter values and employee data out
of performance logs.

When validating the dashboard and portal, also run
`scripts/test-isolated.sh tests/test_dashboard_isolation.py tests/test_client_portal.py tests/test_release_features.py`.
These verify organization switching, active contract scope, removal of role
grants and aggregate totals beyond the internal detail limit. Authenticated
responses must remain private and uncached. Do not cache authorization
decisions or share summaries across scopes.

## Extended pooled API drill

Run `bash scripts/test-isolated.sh --mixed-capacity` on a dedicated test
host with the same disposable PostGIS image. This opt-in profile uses the
application's SQLAlchemy pool for requests on one TestClient event loop.
Setup and reconciliation use separate unpooled connections. The drill checks
that all pooled connections are returned after the last cycle.

The 20 cycles alternate two and four writers alongside three reads. There
are 500 registered accounts, 60 distinct writers, 60 retries, four intentional
503 responses and 20 samples per read route. Concurrency peaks at seven.
The runner checks unique receipts after each cycle. Unexpected responses,
a connection leak, or p95 above 1000 ms for dashboard, portal or CSV, or
5000 ms for online or offline attendance fail this profile. Retry timing is
reported separately. The JSON line includes query counts, per-route maximums,
and routes above target. Use the same profile when comparing revisions.

This measures in-process HTTP with synthetic evidence and a local database.
Staging still needs the actual HTTPS path, both API nodes, PostgreSQL replay,
Redis, object storage, representative histories and production peak concurrency.

## Two-process 1,000-request HTTP burst

Run `bash scripts/test-isolated.sh --concurrent-1000` on a dedicated Unix test
machine with Docker, cgroup v2 (including memory.peak), PostGIS 16-3.5 and
sufficient open files (at least 2,048 per process). This opt-in drill runs two
loopback Uvicorn processes against the launcher's own disposable database.
No external target or production credentials are accepted. The fixture creates
1,000 test principals and 4,900 attendance records at one site. Test JWTs are
issued in advance. TLS, login, rate limiting, web, LB, replication, background
jobs, object storage and biometric inference are outside the measurement.

After 20 and 100 warmup requests, each burst opens 1,000 TCP connections,
then sends 700 personal attendance history reads, 200 dashboard summaries
and 100 client overviews split evenly across the API processes. This is a
synchronized burst, not a sustained arrival rate. Latency starts at the
common release time, excluding connection setup. Throughput is successful
responses divided by the full burst duration. Percentiles use nearest rank
on successful responses. Non-200 responses are counted separately.

Review every HTTP_CAPACITY line. A passing test verifies valid responses
and observed concurrency. The separate meets_target field requires p95 at
most 1,000 ms for each route and fewer than 1% errors. CPU seconds are
process time per API and container CPU time for PostgreSQL. Peak RSS and
database cgroup memory are lifetime high-water marks. first_checkout_p95_ms
includes scheduling, authorization work before SQL, pool wait, pre-ping
and connection setup. It does not isolate database execution time.

## Cluster tuning profiles

Use `bash scripts/test-isolated.sh --cluster-1000` for the two-worker-per-host
candidate. It keeps the HTTP workload above, starts four isolated Uvicorn
processes with independent ports, and dispatches 250 requests to each.
The traffic generator divides work explicitly. It does not test the kernel's
distribution across a shared listener. Each child has eight retained
PostgreSQL slots and no overflow. This drill does not run Uvicorn lifespan
tasks or use Redis. Test leader takeover separately with
`python -m pytest --noconftest tests/test_periodic_jobs.py`.

Use `bash scripts/test-isolated.sh --redis-burst` to check 1,000 simultaneous
operations on the same synthetic limiter key. The disposable local Redis
instance should allow exactly 700 and reject 300 with HTTP 429 while the
separate maintenance connection remains usable. Transport TLS and replication
are exercised separately by `sh scripts/test-cluster-redis.sh`.

For a production gate, retest with real cluster processes, CLB health checks,
Nginx, Redis TLS, receipt replay, realistic writes and a separate generator.
Compare both warm and cold runs under identical resource limits. Watch for
LB probe timeouts while the API pool is saturated. Per-process HTTP metrics
must be collected from all processes before calculating service-wide rates.

## Gelombang 9 · Latensi HTTP bertingkat

Jalankan dari akar proyek di host uji yang tenang dengan Docker lokal. Unduh image dengan digest dalam [panduan PgBouncer](../.scratch/dashboard-produksi/readiness/w9-pgbouncer.md) sebelum profil ketiga. Setiap perintah membuat basis data sementara sendiri. Jalankan berurutan.

```bash
bash scripts/test-isolated.sh --tiered-1000 direct
bash scripts/test-isolated.sh --tiered-1000 idle
bash scripts/test-isolated.sh --tiered-1000 pgbouncer
```

Keempat proses Uvicorn menerima permintaan melalui loopback dengan delapan koneksi per proses tanpa overflow. Profil direct memeriksa koneksi setiap kali dipinjam. Idle melewati ping jaringan selama 500 ms setelah pengembalian. PgBouncer mempertahankan ping dan membatasi koneksi sisi PostgreSQL menjadi 16 dalam mode transaksi. Jalur konfirmasi dan migrasi tidak ikut melewati proxy.

Dua pemanasan 20 dan 100 diikuti dua putaran 100, 250, 500, 750 dan 1.000. Baca baris JSON `HTTP_CAPACITY` dengan `round` 1 dan 2. Waktu dimulai saat pengiriman pertama sesudah koneksi TCP dibuka. Persentil hanya memakai respons sukses. Periksa juga distribusi status, termasuk 0 untuk kegagalan transport atau parsing dan -1 untuk total riwayat keliru. `overlap` memeriksa bahwa permintaan terakhir masuk sebelum yang pertama selesai di seluruh proses. `first_checkout_p95_ms` mencakup waktu dari awal ASGI hingga koneksi pertama diperoleh, termasuk kerja aplikasi dan pemeriksaan koneksi. Permintaan tanpa checkout tidak masuk metrik itu.

Syarat kelulusan mencakup p95 tiap rute ≤1.000 ms, overlap penuh di setiap tingkat, semua respons valid dan kedua putaran lengkap. Periksa exit code serta `TIER_VERDICT.passed` bersama. Pytest dapat lulus ketika hanya ambang latensi yang gagal. Jangan gunakan hasil loopback untuk menentukan spesifikasi final dua host. Ulangi dengan TLS, load balancer, peran terbatas, data representatif dan beban tulis di staging.

## Gelombang 10 · Antrean dan Redis

Jalankan berurutan pada Docker lokal dengan image PostGIS yang sama dan Redis 7.4 Alpine. Profil yang memakai cache membuat Redis sementara di loopback. Semua profil memakai PostgreSQL langsung tanpa overflow. Pool konfirmasi terpisah berkapasitas dua per proses.

```sh
for profile in direct redis tuned compact wide
do
  bash scripts/test-isolated.sh --tiered-1000 "$profile" || break
done
```

| Profil | Proses per host simulasi | Pool HTTP per proses | Ping setelah idle (ms) | TTL cache (detik) |
|---|---:|---:|---:|---:|
| direct | 2 | 8 | 0 | 0 |
| redis | 2 | 8 | 0 | 2 |
| tuned | 3 | 8 | 500 | 2 |
| compact | 2 | 4 | 500 | 2 |
| wide | 4 | 6 | 500 | 2 |

Di setiap worker, `queue_p95_ms` mengukur operasi get pada antrean internal SQLAlchemy, termasuk pengambilan langsung dan waktu penjadwalan saat menunggu. Ini mengecualikan pembukaan socket dan pre-ping. `statement_p95_ms` mencakup durasi eksekusi via driver, jaringan serta penjadwalan sampai callback sesudah eksekusi. `statements` menghitung perintah sukses yang diamati SQLAlchemy. Periksa kembali instrumentasi antrean saat memperbarui SQLAlchemy. Penanda waktu hanya aktif pada worker benchmark.

`redis.keyspace_hits` dan `redis.keyspace_misses` adalah selisih INFO stats seluruh Redis sementara tiap lonjakan. Nilai ini bukan jaminan isi cache digunakan setelah validasi. Syarat penerimaan mencakup seluruh respons HTTP 200, isi riwayat sesuai, overlap dan p95 tiap rute ≤1.000 ms di kedua putaran. Periksa `TIER_VERDICT` per profil.

## Gelombang 11 · Dua server API simulasi dan TLS

Jalankan pengujian secara berurutan dari akar proyek dengan Docker lokal, Node.js, OpenSSL yang mendukung `-addext` dan batas file descriptor di atas 2.100 untuk proxy. Gunakan image lokal PostGIS dan Redis yang sama dengan Gelombang 10.

```sh
.venv/bin/python -m pytest --noconftest -q tests/test_capacity_tls.py
bash scripts/test-isolated.sh --tiered-1000 lb
bash scripts/test-isolated.sh --tiered-1000 lb6
bash scripts/test-isolated.sh --tiered-1000 lb8
```

Profil lb, lb6 dan lb8 memakai dua, tiga dan empat worker per server simulasi. Masing-masing worker memiliki empat koneksi HTTP menuju PostgreSQL, overflow nol dan pemeriksaan idle 500 ms. TTL Redis dua detik. Seluruh worker membaca basis data dan Redis sementara yang sama.

Proxy Node terpisah mendengarkan satu port loopback acak dengan sertifikat sekali pakai. Klien memverifikasi sertifikat dan IP. Proxy meneruskan satu koneksi per permintaan secara round-robin, bergantian antara dua kelompok worker Uvicorn pada satu Mac. Worker indeks genap mewakili server A, indeks ganjil server B. Periksa `server_requests` dengan jumlah sama di tiap kelompok, `overlap`, seluruh status HTTP dan p95 masing-masing rute di dua putaran. Waktu diukur setelah koneksi dan negosiasi TLS awal, dari pengiriman pertama hingga pembacaan dan pemeriksaan respons. Handshake baru, jaringan antarhost, autentikasi sesi browser, Next.js, kegagalan host, tulis dan replikasi tidak diukur.

Jangan memasang proxy uji pada host publik. HAProxy produksi meneruskan trafik ke web dan menolak akses publik langsung ke API. Gunakan `scripts/test-cluster-lb.sh` untuk uji terpisah atas kebijakan failover HAProxy. Kapasitas akhir perlu diuji lewat jalur sebenarnya di staging dengan pembangkit beban terpisah.

## Gelombang 12 · PostgreSQL native dan HAProxy

### Laboratorium lokal

Gunakan Docker lokal, HAProxy pada PATH, OpenSSL dan lingkungan Python proyek. Buat image uji untuk arsitektur daemon. Contoh berikut memakai ARM64. Pada Linux x86-64 gunakan linux/amd64.

```sh
docker buildx build --platform linux/arm64 --load -t attendance-capacity-postgis:16 - <docker/capacity-postgis.Dockerfile
RUN_LOCAL_HAPROXY=1 .venv/bin/python -m pytest --noconftest -q tests/test_capacity_haproxy.py tests/test_capacity_tls.py
bash scripts/test-isolated.sh --tiered-1000 native
bash scripts/test-isolated.sh --tiered-1000 native6
.venv/bin/python scripts/drill_cluster_failover.py --native
sh scripts/test-cluster-lb.sh --burst-1000
```

Jalankan satu per satu. Wrapper memeriksa arsitektur mesin, daemon dan image, kemudian memeriksa `SELECT version()` dari PostgreSQL sementara. Profil native dan native6 memakai dua dan tiga worker per kelompok dengan PostgreSQL langsung, pool HTTP empat per proses, ping setelah idle 500 ms dan TTL dua detik. Dua kelompok pada satu mesin memakai HAProxy lokal dengan sertifikat sementara dan pemeriksaan /health/live. Pemanasan HTTP menggunakan koneksi TLS yang sama sebelum gelombang GET. Pengukuran tidak mencakup pembentukan koneksi dan tidak menilai kinerja klien baru.

Setelah dua putaran, peluncur menghentikan proses kelompok B buatannya sendiri dan menunggu statistik HAProxy menunjukkan B DOWN serta A UP. Dua lonjakan tambahan masing-masing berisi 1.000 permintaan ke A. Angka convergence_ms mengukur waktu sampai status tersebut teramati. Tidak ada permintaan aplikasi terukur selama masa tunggu. Periksa TIER_VERDICT dan status HTTP, overlap, jumlah per kelompok, serta p95 setiap rute. Kedua profil native mengembalikan status gagal jika satu saja ambang terlewat. Uji konfigurasi web HAProxy yang terpisah memakai layanan sintetis. Latihan database menguji replikasi dan promosi dengan penanda sintetis tanpa trafik API.

### Staging dua mesin khusus

1. Ikuti [pemeriksaan PostgreSQL native](../.scratch/dashboard-produksi/readiness/w12-postgresql.md) dan pastikan kedua laporan berasal dari klaster uji yang sama, versi kandidat sama, serta tidak ada tujuan produksi. Gunakan mesin ketiga untuk mengirim beban.
2. Siapkan berkas sesi sintetis sementara di luar repositori, hanya dapat dibaca pemilik (mode 0600). Bentuk JSON memuat `environment` bernilai `staging`, `origin` sama persis dengan asal HTTPS tanpa garis miring akhir, `synthetic` bernilai true, dan objek `sessions`. Isi tiga larik nilai cookie sa_access berbeda dan belum kedaluwarsa dari alur masuk web biasa. Larik history berisi 700 sesi dengan tujuh catatan per pegawai, dashboard 200 sesi berizin dan portal 100 sesi klien. Jangan memakai akun riil atau memasukkan nilai cookie ke log, argumen, atau git.
3. Jalankan dari akar proyek dengan direktori laporan dan berkas sesi yang tersedia lokal. Gunakan hanya asal staging yang ditunjuk dan sah untuk jendela pengujian.

```sh
.venv/bin/python -m scripts.staging_capacity --confirm-isolated-staging \
  --staging-origin "$STAGING_ORIGIN" --sessions "$STAGING_SESSIONS_FILE" \
  --reports primary.json secondary.json
```

Uji mengirim GET ke /api/backend melalui Next.js dengan verifikasi TLS, tanpa pengalihan, refresh atau pengulangan. Koneksi pertama mencakup handshake. Uji berhenti pada galat HTTP, transport atau bentuk data yang tidak sesuai. Kode 3 menandai kegagalan target klien. client_overlap hanya menunjukkan permintaan klien bersamaan. Bukti 1.000 permintaan aktif di aplikasi dan distribusi per node harus diambil dari telemetri server. Bandingkan keadaan dua node, satu node, dan trafik saat peralihan. Peluncur staging tidak menghentikan host atau mengubah data klaster secara otomatis. Ikuti prosedur fencing dan pemulihan yang disetujui untuk perubahan peran database.
