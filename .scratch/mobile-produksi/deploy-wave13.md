# Gelombang 13 · Pemeriksaan produksi sebelum login dan pemulihan

## Cakupan

[Peluncur produksi](../../scripts/production_compose.py) menerima `--expected-origin` pada check, initialize dan release. [Panduan deployment](../../docs/PRODUCTION_DEPLOYMENT.md) memakai nilai yang ditentukan terpisah dari konfigurasi. Ini mencegah seluruh layanan konsisten pada domain yang salah. Tanpa opsi tersebut peluncur tetap memeriksa konsistensi internal.

- Nama host harus berbentuk domain HTTPS kanonis. Origin harus sama pada Caddy, API MFA, CORS, build dan runtime web. Periksa kunci BFF, jalur internal API, cookie Secure, SameSite dan identitas bootstrap. Proses lain tidak boleh menerima kunci BFF.
- Saat initialize dan release, pemeriksaan runtime migrasi memakai skema LoginRequest sebelum migrasi dijalankan. Alamat yang terlihat valid secara sederhana masih bisa ditolak oleh skema login. Pengujian memakai alamat sintetis dan memastikan nilai masukan tidak tercetak. Jika inisialisasi berhenti setelah volume dibuat, pertahankan volume dan investigasi penyebab sesuai panduan.
- Pekerjaan pemulihan harus memakai profil restore, satu eksekusi, sistem berkas hanya baca, identitas yang cocok dan CA standby hanya baca. Periksa kesesuaian kunci backup, DSN standby dan kunci publik cutover terhadap salinan konfigurasi yang telah divalidasi. Batasi variabel pemulihan ke pekerjaan tersebut.
- [Pemeriksa bukti](../../scripts/check_receipt_stack.py) menolak kunci JSON berulang sampai tingkat bersarang pada status backup dan tanda terima CI. Status harian maksimal 26 jam mengukur kesegaran pemeriksaan. Target RPO 15 menit dan RTO dua jam tetap harus diukur saat pemulihan.

## Bukti lokal

25 tes sintetis lulus. [10 tes unit](../../tests/test_deployment_identity.py) termasuk [pemeriksaan primer dan replika](../../tests/test_receipt_stack.py), serta [15 tes Compose](../../tests/test_production_compose.py) dengan satu peringatan deprekasi pytest-asyncio. Ruff dan pemeriksaan spasi perubahan lulus. Perintah dijalankan dari akar proyek. Pengujian Compose perlu plugin lokal dan hanya menjalankan config. Modul pytest disalin ke direktori sementara untuk menghindari fixture database proyek.

```bash
.venv/bin/python -m unittest tests.test_deployment_identity tests.test_receipt_stack
(
  set -e
  root="$PWD"
  tmp=$(mktemp -d)
  cp tests/test_production_compose.py "$tmp/"
  cd "$tmp"
  env -i PATH="$PATH" HOME="$HOME" PYTHONPATH="$root" APP_ENV=test \
    DATABASE_URL=postgresql+asyncpg://invalid@127.0.0.1:1/attendance_test \
    REDIS_URL=redis://127.0.0.1:1/0 SECRET_KEY="$(openssl rand -hex 32)" \
    BOOTSTRAP_ADMIN_PASSWORD="$(openssl rand -hex 32)" \
    "$root/.venv/bin/python" -m pytest --noconftest --show-capture=no --tb=short -q test_production_compose.py
)
```

## Verifikasi eksternal

Belum ada pembacaan berkas produksi, akses DNS publik, perubahan server, pembuatan volume atau eksekusi pemulihan. Gunakan langkah 5 panduan dengan berkas privat resmi dan origin `https://attendance.griyaresikmandiri.com`. Verifikasi TLS, penyiapan passkey admin dan login melalui browser aktual, replikasi lintas host dan latihan pemulihan sebelum keputusan [34](verification-34.md). [Tiket 26](verification-26.md) tetap memerlukan bukti pemulihan database dan objek di host terpisah. Persetujuan CI serta identitas penerbit harus diperiksa secara independen.
