# Staging dashboard dan keamanan fixture

## Pengujian otomatis

Jalankan dari root dengan Docker lokal, image PostGIS 16-3.5 yang sudah ditarik dan dependensi Python proyek. Gunakan data sintetis. Setiap eksekusi memakai salinan kode tanpa berkas lingkungan, container baru dengan tmpfs dan port acak di loopback. Skrip menghentikan container miliknya saat selesai.

```bash
scripts/test-isolated.sh tests/test_disposable.py tests/test_health.py
scripts/test-isolated.sh tests/test_dashboard_isolation.py tests/test_reports_api.py
```

Sebelum DDL pertama, fixture mensyaratkan APP_ENV test, URL asyncpg loopback tanpa parameter pengalihan, port khusus, nama attendance_test dan penanda acak yang cocok dengan komentar database pada koneksi yang sama. CI memasang penanda hanya pada service PostGIS milik job. Jangan menambahkan penanda pada database lama. Bila ditolak, hentikan dan buat lingkungan baru. Jangan mencetak URL atau isi konfigurasi. Unit test penolakan memakai objek tiruan.

## Staging dashboard sintetis

Gunakan [Compose dashboard](../docker-compose.dashboard-staging.yml) secara mandiri. Jangan gabungkan dengan Compose utama, mobile, pemulihan atau produksi. Mesin operator memerlukan Docker Compose v2.24 atau lebih baru. Jalankan pemeriksaan tanpa memulai service.

```bash
# Validasi Compose dan skema login, tanpa menjalankan layanan
.venv/bin/python scripts/check-staging.py --startup
# Tes awal dengan PostGIS sementara dan Chromium Playwright lokal
scripts/mobile-regression.sh passkey
```

Pemeriksaan menghasilkan kredensial acak sementara dan memeriksa hasil render tanpa mencetak rahasia. Gunakan akun OS tersendiri di host uji. Untuk penyiapan pertama, buat satu berkas di luar repositori. Generator menolak menimpa berkas lama. Simpan berkas selama volume tersebut dipakai.

```bash
mkdir -p "$HOME/.config/smart-attendance"
python3 scripts/staging-config.py "$HOME/.config/smart-attendance/dashboard-stage.env"
```

Gunakan fungsi berikut dalam shell khusus. Lingkungan minimal mencegah variabel shell produksi mengambil alih konfigurasi. Jangan gunakan perintah config tanpa opsi quiet pada konfigurasi persisten.

```bash
dashboard_stage_compose() {
  env -i PATH="$PATH" HOME="$HOME" docker compose \
    -p attendance-dashboard-staging \
    --env-file "$HOME/.config/smart-attendance/dashboard-stage.env" \
    -f docker-compose.dashboard-staging.yml "$@"
}
dashboard_stage_compose config --quiet
dashboard_stage_compose up -d --build --wait --wait-timeout 240
dashboard_stage_compose ps
```

Pastikan nama proyek khusus ini belum digunakan oleh deployment lain. API menjalankan migrasi dan bootstrap pada database attendance_staging di jaringan privat. APP_ENV production mengaktifkan validasi ketat di staging. PostgreSQL, replika fisik sintetis, Redis dan volume foto tidak dibagikan.
Slot `stage_receipts` harus streaming sebelum API siap. Hanya gunakan volume baru.
Jangan sambungkan volume replika dari proyek lain. Profil ini menguji replay
pada satu host. Produksi tetap memerlukan host terpisah. API dan dependensi tidak memublikasikan port. Web hanya menerima koneksi di 127.0.0.1 port 3390 dan menghubungi stage-api melalui /api/v1. Siapkan DNS lokal dan reverse proxy TLS tepercaya untuk https://staging.attendance.test ke port itu dengan Host asli serta X-Forwarded-Proto https. Pertahankan cookie Secure dan MFA. Ikuti prosedur pendaftaran passkey admin pada host khusus. Jangan memakai kredensial nyata, akun pelanggan atau notifikasi eksternal.

## Aktivasi akun awal

Dashboard menggunakan asal HTTPS `https://staging.attendance.test` untuk build, runtime, CORS dan passkey. Akun sintetis awal untuk database baru adalah `admin@dashboard-staging.example.org`. Alamat berakhiran `.test` ditolak skema email login meskipun valid sebagai nama host staging. Bootstrap memeriksa kredensial dengan skema login sebelum membuat pengguna. Bootstrap tidak mengubah akun lama. Jika akun lama tidak valid, gunakan prosedur pemulihan yang sah atau lingkungan sintetis baru dengan volume terpisah dan kosong. Jangan menghapus volume lama.

Untuk staging yang sudah aktif dengan HTTPS tepercaya, ikuti [prosedur verifikasi operator](device-binding.md#phase-4-implementation) memakai akun uji dan kanal independen terverifikasi. Gunakan fungsi Compose di atas dalam terminal privat.

```bash
dashboard_stage_compose exec stage-api python -m scripts.provision_security --interactive --primary-origin
```

Jangan salin kode ke log. Setelah pendaftaran passkey, simpan kode pemulihan, masuk, keluar lalu masuk lagi. Tes otomatis `passkey` hanya memakai autentikator virtual, data sintetis dan halaman yang dicegat lokal. Tes ini memeriksa bootstrap dan API FastAPI dengan fixture PostGIS kosong, tanpa menilai DNS, TLS atau reverse proxy sebenarnya.

## Latihan kegagalan

Lakukan hanya pada proyek sintetis ini saat kosong dari pengguna. Periksa identitas container serta volume melalui ps dan pastikan pemantauan membaca /health/ready dari jaringan privat. Jaga absensi dan SOS produksi tetap terpisah. Jangan menjalankan fixture destruktif di staging.

1. Ambil baseline dari stage-api dengan curl ke http://127.0.0.1:8000/health/ready dan /health/live. Keduanya harus 200.
2. Jeda satu dependensi milik proyek. Catat respons readiness 503, liveness 200 dan log readiness degraded. Jangan simpan log mentah. Pulihkan dependensi sebelum menguji yang lain.

```bash
probe_dashboard_stage() {
  case "$1" in stage-db|stage-cache) ;; *) return 2 ;; esac
  (
    set -eu
    trap 'dashboard_stage_compose unpause "$1"' EXIT
    dashboard_stage_compose pause "$1"
    for endpoint in ready live; do
      dashboard_stage_compose exec -T stage-api curl -sS -o /dev/null -w '%{http_code}\n' \
        "http://127.0.0.1:8000/health/$endpoint"
    done
  )
}
probe_dashboard_stage stage-db
dashboard_stage_compose exec -T stage-api curl -fsS http://127.0.0.1:8000/health/ready
```

3. Konfirmasikan 200 dan log readiness recovered. Ulangi dengan stage-cache. Untuk replika, hentikan hanya stage-replica dalam proyek sementara, pastikan readiness 503 dan liveness 200, kemudian jalankan kembali dan periksa readiness 200. Jika shell terputus, jalankan unpause untuk service tersebut. Peringatan berupa log terstruktur per proses. Verifikasi pengiriman ke petugas secara terpisah sebelum pilot.
4. Akhiri dengan `dashboard_stage_compose stop`. Pertahankan volume untuk pemeriksaan. Jika isolasi gagal, hentikan aktivasi dan jangan alihkan BFF ke layanan produksi.
