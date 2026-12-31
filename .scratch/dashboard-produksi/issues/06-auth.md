# 06 · Pastikan autentikasi dan sesi aman

Status: ready-for-agent

Prioritas: P0 · Fase 1 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q178, Q180

Prasyarat: [02](02-scope.md)

## Tujuan dan kondisi

Tersedia alur keamanan web. Aktivasi perangkat produksi memiliki pembatasan tersendiri.

**Tujuan** — Uji dua faktor, passkey Super Admin, batas sesi 30 menit dan 12 jam, verifikasi ulang lima menit dan pencabutan sesi.

## Lingkup dan batas

Ikuti ADR 0024 dan batas perangkat. Pertahankan faktor kedua yang sudah terdaftar. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Sesi monitor tidak dapat membuka administrasi tanpa verifikasi baru dan logout seluruh perangkat membatalkan sesi.
- [x] Uji sesi kedaluwarsa dan akun dengan peran benar tetapi lingkup salah.
- [x] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Tahan aktivasi dan pertahankan pemeriksaan identitas yang telah berlaku.

## Titik pemeriksaan dan acuan uji

[app/services/web_security.py](<../../../app/services/web_security.py>) · [tests/test_web_security.py](<../../../tests/test_web_security.py>) · [docs/device-binding.md](<../../../docs/device-binding.md>)

## Bukti penyelesaian

[Bukti lokal dan risiko tersisa](../fase-1/sesi.md)

## Comments

2026-12-31 · Batas waktu, mode monitor dan pencabutan lintas perangkat diterapkan. Migrasi meminta login web ulang. UAT perangkat fisik masih terbuka.

1 Januari 2027 WIB · [Pengamanan API dan PostgreSQL Gelombang 4](../readiness/w4-compose.md). Status rilis tetap ditahan.
