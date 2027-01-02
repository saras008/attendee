# Audit aplikasi Flutter dan API · gelombang 10

1 Januari 2027 WIB · basis backend 86b6f0a dan mobile 26d28ea dengan perubahan lokal. Bukti tambahan untuk [audit 28](issues/28-audit.md), [regresi 33](issues/33-uat.md) dan [lima peran 36](issues/36-peran.md). Tidak ada akses ke DNS produksi, layanan aktif, basis data, rahasia, atau perangkat fisik.

## Perubahan dan hasil

- [Katalog rute](../../mobile/lib/core/network/api_endpoints.dart) menghapus deklarasi pembacaan satu sesi biometrik yang tidak terpasang dan tidak memiliki pemanggil. Pembuatan dan verifikasi sesi tetap menggunakan POST.
- [Perangkat](../../mobile/lib/features/profile/data/repositories/device_access_repository.dart) mengodekan ID sebagai satu segmen untuk transfer, keputusan dan pencabutan. [Regresi ID](../../mobile/test/features/field_repositories_test.dart) gagal sebelum perbaikan ketika slash, tanda tanya dan pagar masuk ke path secara mentah. Setelah perbaikan, 4/4 tes repositori lulus. API dan kebijakan izin tidak berubah.
- [Pemeriksa kontrak](../../scripts/mobile_api_contract.py) menghasilkan OpenAPI dari aplikasi FastAPI lokal di direktori kerja sementara, dengan konfigurasi sintetis dan tanpa memulai siklus layanan. Pada snapshot ini terdapat 430 path OpenAPI. Semua 90 deklarasi katalog terpetakan ke path dan 141 pasangan metode serta pola path yang berbeda cocok pada cakupan yang dipindai.
- [Workflow mobile](../../.github/workflows/ci.yml) memeriksa kontrak sebelum build. [Pembuatan paket QA](../../scripts/mobile_test_kit.py) menjalankan pemeriksaan yang sama sebelum menghasilkan ZIP, baik untuk simulasi maupun kandidat staging. Kegagalan kontrak menahan pembuatan paket. Workflow jarak jauh dan penerbitan tidak dijalankan.
- 8 tes pemindai dan 3 tes kit lulus. Flutter Analyze bersih. Regresi lengkap Flutter lulus 307/307. Ruff dan pemeriksaan spasi pada perubahan kedua repositori bersih untuk berkas audit.

## Pemetaan 16 fitur

Jumlah pasangan unik per modul termasuk panggilan yang digunakan lebih dari satu modul. Angka tidak dapat dijumlahkan sebagai jumlah endpoint server. Satu operasi server dengan dua nilai path tetap juga dapat menghasilkan dua pola pemanggilan.

| Modul | Pasangan | Modul | Pasangan |
|---|---:|---|---:|
| Pengumuman | 3 | Absensi | 21 |
| Autentikasi | 7 | Biometrik | 2 |
| Cleaning | 13 | Driver | 21 |
| Darurat | 4 | Notifikasi | 7 |
| Beranda | 9 | Cuti | 7 |
| Patroli | 17 | Profil dan bantuan | 11 |
| Bukti | 6 | Roster dan BKO | 9 |
| Jadwal tim | 3 | Tamu | 4 |

Pemeriksaan juga mencakup shell (1), konfigurasi (1), media (1), push (2), dan sinkronisasi bersama (6).

## Ulangi dari akar proyek

Gunakan lingkungan Python proyek dengan dependensi dari requirements.txt dan checkout mobile dengan dependensi Flutter yang sudah tersedia.

```sh
.venv/bin/python -m unittest scripts.test_mobile_api_contract scripts.test_mobile_kit
.venv/bin/python -m scripts.mobile_api_contract
(cd mobile && flutter analyze --no-pub && flutter test --no-pub --concurrency=3 -r expanded)
```

## Batas dan penanganan kegagalan

Pemindai statis mengenali pola pemanggilan Dart proyek, bukan semua bentuk sintaks Dart. Daftar tujuan variabel di FORWARDED harus diperiksa ketika menambah pembungkus atau mengubah jalur antrean. Tinjau pemetaan saat struktur direktori berubah. Periksa deklarasi, metode, keberadaan nama parameter query wajib, kehadiran body, nama kolom wajib pada literal tanpa spread, dan tipe dasar List/Map terhadap array/object yang diketahui. Tidak memvalidasi nilai runtime, struktur DTO lengkap, penugasan, urutan pencocokan router, presigned PUT ke penyimpanan objek, atau hak akses pengguna nyata.

Jika ada selisih, tahan kandidat dan perbaiki pemanggil atau kontrak di kedua sisi. Ulangi pemeriksaan serta build dari revisi bersih yang disetujui. Paket sintetis gelombang 9 dibuat sebelum perubahan ini. Jangan gunakan paket lama sebagai bukti revisi baru. Tidak ada migrasi. Untuk rollback gunakan pasangan aplikasi/API kompatibel yang telah diverifikasi dan pertahankan antrean lokal. [Pengujian staging, lima peran dan UAT](release-wave9.md) masih membutuhkan kandidat resmi.

## Paket simulasi baru

Pasangan staging sintetis versi 1.0.0+7001 dibuat ulang setelah perbaikan URI perangkat. [Manifest sumber](../../dist/mobile/ticket-01-synthetic-un2na8ag/SOURCE.sha256) cocok untuk 308/308 berkas. Hash APK dan AAB sesuai [laporan pasangan](../../dist/mobile/ticket-01-synthetic-un2na8ag/verified/verification.json). [ZIP simulasi](../../dist/mobile/ticket-01-synthetic-un2na8ag/simulation.zip) teruji utuh, berisi panduan, metadata dan 27 baris observasi serta 63 baris UAT kosong. Artefak lokal ini berada di luar Git. Perintah reproduksi ada di [laporan rilis](release-wave9.md).

URL sintetis dan kunci sementara hanya untuk verifikasi kemasan. Jangan gunakan sebagai kandidat UAT, login atau publikasi. Build memperingatkan kompatibilitas plugin Kotlin dan penggunaan API Java yang akan dihentikan.
