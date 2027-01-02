# Gelombang 14 · Login admin pertama dan pemulihan PostGIS

**Lulus pada 2 Januari 2027 WIB** · Satu uji integrasi selama 30,00 detik di pytest, peluncur keluar 0. Dua peringatan deprekasi terkait Starlette TestClient dan kebijakan event loop pytest-asyncio. Kedua basis data menunjukkan revisi `0123_site_performance`. Profil admin berhasil dibuka kembali dalam **7,238 detik** sejak persiapan pemulihan ke target yang sudah menyala. Hitungan baris token refresh sumber tetap satu, sementara target bertambah dari satu menjadi dua. Login baru memakai tantangan dan bukti baru dengan passkey yang sama. Pemakaian ulang bukti ditolak dengan HTTP 409 sebelum dan sesudah pemulihan.

## Cara mengulang

Dari akar proyek, sediakan lingkungan Python proyek, Docker dengan citra lokal postgis/postgis:16-3.5, dependensi frontend, Node dan Chromium Playwright lokal. Gunakan salinan peluncur yang dibaca utuh sebelum proses berjalan.

```sh
bash -c "$(cat scripts/test-isolated.sh)" scripts/test-isolated.sh \
  --passkey-restore https://attendance.griyaresikmandiri.com
```

[Peluncur](../../scripts/test-isolated.sh) membuat dua kontainer PostGIS terpisah, volume data tmpfs, port loopback acak dan penanda per basis data. Tidak ada masukan DSN dari pengguna. Salinan proyek sementara tidak memuat .env. Jangan memakai fixture ini untuk menyentuh server nyata.

## Alur yang diperiksa

1. [Instalasi](../../tests/passkey_restore.py) memeriksa penanda dan ketiadaan tabel aplikasi. Provisioner proyek membuat peran PostgreSQL dengan sandi sementara berbeda. Migrasi Alembic dari kosong sampai head dan bootstrap memakai peran migrasi. Hak akses diterapkan kembali dan permintaan API memakai peran aplikasi.
2. [Chromium](../../tests/test_web_passkey_browser.py) memakai autentikator virtual dan kode passkey TypeScript frontend. Navigasi ke origin yang diuji dicegat secara lokal. Sasaran pertama adalah memastikan onboarding admin, penolakan fallback TOTP, registrasi, bootstrap ulang tanpa mengganti akun, penerbitan tantangan, validasi passkey, penolakan bukti berulang dan kecocokan ID profil.
3. pg_dump membuat arsip logis tanpa kepemilikan atau ACL. [Vault proyek](../../app/backups/vault.py) mengenkripsi arsip dengan kunci sementara. Target dimulai dari template0. Peran terkait kebijakan RLS disiapkan sebelum pg_restore. Arsip harus berhasil didekripsi dan lolos pemeriksaan metadata sebelum pemulihan satu transaksi dan penerapan kembali grant.
4. Cocokkan revisi, identitas dan jumlah token di target. Ulangi bootstrap dan login menggunakan passkey yang terdaftar sebelumnya. Bukti yang dipakai ulang wajib ditolak. Cocokkan profil admin dan pastikan penambahan sesi hanya terjadi pada target. Peran administrator PostgreSQL pada fixture dipakai untuk menyiapkan basis data, menyediakan kontak verifikasi sintetis, menjalankan utilitas backup dan memeriksa keadaan. Permintaan HTTP menggunakan peran API. Skenario ini tidak memvalidasi hak akun backup produksi atau retensi token sesudah insiden.

## Batas kesimpulan

Uji pertama dengan basis data bawaan citra PostGIS menemukan tabrakan skema tiger. Target dibuat dengan template0 secara eksplisit agar objek tersebut hanya datang dari arsip. Tidak ada DROP, penimpaan basis data sumber atau pembersihan stack pengembangan.

Login memakai FastAPI TestClient dan browser virtual dengan simulasi header internal BFF. Hasil tidak mencakup DNS, sertifikat TLS, proxy, web BFF aktual, browser fisik, penyimpanan kunci di perangkat, pengiriman kontak melalui penyedia, orkestrasi seluruh Compose atau restart host. Pengukuran waktu lokal hanya dari persiapan pemulihan hingga profil bisa diakses. Pemulihan bukti, replay WAL, sesi yang perlu dicabut setelah insiden, akses kunci independen dan pengujian lintas host tetap mengikuti [tiket 26](verification-26.md) dan [panduan deployment](../../docs/PRODUCTION_DEPLOYMENT.md).

## Pengulangan pada revisi 0125_contract

Sesudah kedua migrasi 0124_period dan 0125_contract tersedia, perintah yang sama berhasil kembali pada dua kontainer baru. Alembic mencapai 0125_contract. Waktu persiapan pemulihan sampai profil terautentikasi di target yang sudah berjalan adalah **6,220 detik**. Pytest melaporkan satu lulus dalam 25,47 detik dengan dua peringatan deprekasi dan peluncur keluar 0. Pengukuran awal 7,238 detik berlaku pada 0123_site_performance. Keduanya hanya mencakup simulasi admin lokal.
