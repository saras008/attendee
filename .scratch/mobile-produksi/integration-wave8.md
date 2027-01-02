# Integrasi, regresi dan kesiapan staging · gelombang 8

1 Januari 2027 WIB · Codex · basis backend `86b6f0a` dan mobile `26d28ea` dengan perubahan lokal bersamaan. [Tiket 25](issues/25-lingkungan.md) dan [tiket 33](issues/33-uat.md). Tidak ada login pengguna nyata, perubahan layanan aktif, akses ponsel, penerbitan atau persetujuan rilis.

## Temuan dan perbaikan

- Alamat awal kedua Compose staging berakhiran `.test`. Validator email pada LoginRequest menolaknya sehingga login dapat berhenti dengan HTTP 422 sebelum 2FA. Dashboard dan mobile sekarang menggunakan dua alamat sintetis berbeda di `example.org`. Origin dashboard tetap `https://staging.attendance.test`. Database baru memvalidasi email dan kata sandi awal terhadap LoginRequest sebelum menyimpan pengguna. Tidak ada migrasi skema. Perubahan ini tidak memperbarui akun yang sudah ada.
- [Dashboard](../../docs/dashboard-staging.md) memeriksa kecocokan APP_URL saat dijalankan, NEXT_PUBLIC_APP_URL saat build dan runtime, origin MFA serta CORS. [Mobile](../../docs/mobile-staging.md) memeriksa pemisahan infrastruktur dan fitur eksternal. Dua pemeriksa memvalidasi Settings dan LoginRequest dari hasil render Compose sintetis tanpa memuat berkas lingkungan proyek. Dua tes tambahan memeriksa pengaruh variabel luar dan penolakan tujuh variasi konfigurasi yang salah. CI telah disesuaikan, belum dijalankan dari sini.
- [Tes BFF](../../frontend/src/app/api/auth/login/staging.test.ts) menggunakan rute Next.js dan CSRF sesungguhnya dengan upstream tiruan. Tes menolak origin lama, memeriksa cookie browser yang sama melalui pendaftaran dan autentikasi serta memastikan cookie akses dan refresh baru diterbitkan setelah autentikasi. [Tes Chromium](../../tests/test_web_passkey_browser.py) menggunakan FastAPI, autentikator virtual dan halaman lokal. Akun Super Admin berasal dari bootstrap pada skema kosong dengan penanda database sekali pakai. Jalur ini masih memakai perantara BFF tiruan.

## Reproduksi

Jalankan dari akar proyek setelah menyiapkan dependensi Python, Node, Chromium Playwright, Flutter dan image PostGIS yang dijelaskan dalam [runbook dashboard](../../docs/dashboard-staging.md). Gunakan [peluncur regresi](../../scripts/mobile-regression.sh) dan tunggu setiap tahap selesai sebelum mengukur kapasitas.

```bash
bash scripts/mobile-regression.sh checks
bash scripts/mobile-regression.sh unit
bash scripts/mobile-regression.sh passkey
bash scripts/mobile-regression.sh integration
bash scripts/mobile-regression.sh web
bash scripts/mobile-regression.sh mobile
(cd frontend && npm run typecheck && npm test -- --maxWorkers=1)
```

## Hasil dan batas

- Validasi Compose dan skema login kedua lingkungan lulus, termasuk dua tes konfigurasi. Sebanyak 75 tes tanpa database lulus (66 Python proyek termasuk lima pemeriksaan sampel staging, lima alat performa, empat konfigurasi rilis). Tujuh tes pemeriksa UAT yang juga dijalankan dalam tahap checks sudah tercakup.
- Bootstrap dan keamanan web lulus 20/20 dalam 412,35 detik dengan dua peringatan depresiasi di Starlette dan pytest-asyncio. Autentikator virtual berhasil mendaftarkan passkey dan masuk sesudah bootstrap. Permintaan TOTP untuk Super Admin ditolak.
- Integrasi PostGIS lulus 28/28 dalam 84,31 detik dengan dua peringatan depresiasi. Termasuk empat tes panel kesehatan mobile, sinkronisasi bertanda tangan serta [penolakan bootstrap](../../tests/test_bootstrap_login.py) untuk dua alamat lama dan kata sandi terlalu panjang. Pengulangan bootstrap tidak mengubah akun. Sebagian tes UAT dan metrik sudah tercakup dalam unit, sehingga angka tidak dijumlahkan.
- Web lulus 310/310 dalam 72 berkas tes termasuk BFF, CSRF dan panel kesehatan. Pemeriksaan TypeScript serta ESLint khusus tes staging bersih.
- Flutter lulus 301/301 setelah pengulangan penuh. Percobaan awal menemukan satu kegagalan interpolasi tipografi kamera saat mengganti tema. Flutter analyze tidak menemukan masalah.
- Verifikasi eksternal tetap diperlukan untuk DNS, TLS, reverse proxy dan kedua node produksi. Lakukan onboarding melalui operator berwenang. Untuk akun lama yang tidak valid, gunakan pemulihan yang sah atau stack baru terisolasi. Jangan hapus data lama atau mematikan MFA.
- [UAT](uat-33.md) tetap memerlukan kandidat tersertifikasi, perangkat fisik dan 14 peserta. Pengujian lokal ini tidak memberi izin pilot atau distribusi.
