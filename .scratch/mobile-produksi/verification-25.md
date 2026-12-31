# Hasil verifikasi tiket 25

31 Desember 2026 · Codex · Android ARM64 debug pada macOS, Flutter 3.50.1, SDK 37. Revisi induk 0bab090 dan mobile 26d28ea dengan perubahan lokal. [Panduan](../../docs/mobile-staging.md) · [Tiket](issues/25-lingkungan.md)

## Isolasi lokal

| Pemeriksaan | Hasil aktual |
|---|---|
| Development | com.smartattendance.employee.dev, GRM attendance DEV, emulator 10.0.2.2 port 8000 |
| Staging | com.smartattendance.employee.staging, GRM attendance STAGING, debug USB 127.0.0.1 port 18080. Build staging HTTPS sintetis juga berhasil |
| Identitas production | com.smartattendance.employee, GRM attendance, URL sintetis api.example.test. Hanya untuk inspeksi debug |
| Identitas backend | 19 tes APK lulus dengan PostGIS tmpfs sekali pakai. Termasuk penolakan nama paket dan identitas atestasi lintas lingkungan |
| Model Compose | scripts/check-mobile-staging.py lulus dengan konfigurasi sementara. Tidak ada mount host, layanan data eksternal atau kredensial proyek Firebase |
| Staging berjalan | scripts/staging.sh verify lulus, /health/ready melalui proxy lokal mengembalikan ready. Jaringan private internal berisi empat layanan proyek. Volume staging_database, staging_cache dan staging_photos memakai prefiks smart-attendance-staging |
| Uji penolakan Gradle | 5/5 lulus. Staging ke URL produksi, production ke URL staging, development ke URL produksi, rilis staging USB dan rilis tanpa kunci staging ditolak |
| Aplikasi | 176 tes Flutter lulus. Analisis empat berkas Dart yang diubah bersih. Analisis seluruh Flutter masih menghasilkan 1 peringatan dan 11 info di berkas lain |
| Distribusi | Manifest 3 APK debug memuat ID, label dan MainActivity yang diharapkan. APK staging USB lolos apksigner verify v2. Tidak ada deployment produksi |

## Reproduksi

Dua ekspor bersih menghasilkan manifest 249 masukan identik. SHA256 manifest d47b8d94fe0487829d1fb352ab991215f9da2986f98ceb9e16cac495111b5b3f. Flutter pub get offline dengan lockfile ketat berhasil. Artefak lokal berada di dist/mobile/ticket-25 di luar direktori flutter clean. Folder ini sengaja tidak dilacak Git.

- APK staging-debug.apk — a7aea9703b5d6dde9b328a5d3b7b76815b71cfc2083f18f0ef51193a8006b67a.
- Arsip mobile-source.zip — efa9ce603e845659f9e89314acc49fac3543fb88a426f9138df711887b4bf62c.
- Rebuild di path berbeda — ba3465babc9e22d3c00229f11d520a5d560075086cc93c628598e36db12b3090. Versi 1.0.0+10, aktivitas dan identitas sama. Empat entri dari 542 berbeda menurut CRC, yaitu kernel_blob.bin dan libdartjni.so untuk tiga ABI.

- Rebuild bersih dari ZIP pada path kerja semula dengan SDK dan kunci debug lokal yang sama menghasilkan SHA256 yang sama dengan APK pertama. Perbandingan byte menggunakan cmp lulus.

## Batas dan pemulihan

Belum ada pemasangan HP fisik, CI remote, Firebase aktif, AAB atau rilis bertanda tangan produksi. Revisi Git lokal berbeda dari gitlink induk. Arsip sumber mencakup plugin lokal, aset dan masukan Android. Tinjau revisi dan hak baca submodule sebelum CI remote. Gitlink dan perubahan pengguna tidak di-commit. Gunakan stop sesuai panduan untuk menghentikan layanan tanpa menghapus volume. Jangan memindahkan antrean atau kunci antarlingkungan.

Saat pengerjaan paralel, docker-compose.staging.yml yang belum terlacak sempat tertimpa. Versi awal tidak tersedia di Git. Entri itu sekarang merujuk ke docker-compose.dashboard-staging.yml yang dibuat terpisah oleh pekerjaan dashboard. Pemeriksaan dashboard dan rendering entri kompatibilitas lulus. Mobile hanya memakai docker-compose.mobile-staging.yml.
