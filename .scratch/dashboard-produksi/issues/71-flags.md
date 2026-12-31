# 71 · Pisahkan aktivasi fitur produksi

Status: ready-for-agent

Prioritas: P0 · Fase 7 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q139, Q206

Prasyarat: [02](02-scope.md)

## Tujuan dan kondisi

Portal umum hanya baca dan menggunakan batas kontrak aktif. Driver memiliki alur khusus.

**Tujuan** — Pisahkan portal, Roster, Billing, pengaduan, permintaan dan dokumen di UI dan API.

## Lingkup dan batas

Ikuti ADR 0005, 0026 dan 0034. Hindari akses langsung ke bukti kehadiran. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Menyalakan portal hanya baca tidak membuka Billing atau rute preview lain.
- [x] Uji dua klien satu lokasi dan akses setelah kontrak berakhir.
- [x] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Tutup kemampuan baru dengan mempertahankan pembatasan akses dan riwayat.

## Titik pemeriksaan dan acuan uji

[app/client_portal/service.py](<../../../app/client_portal/service.py>) · [tests/test_client_portal.py](<../../../tests/test_client_portal.py>) · [frontend/src/lib/auth/permissions.ts](<../../../frontend/src/lib/auth/permissions.ts>)

## Bukti penyelesaian

[Bukti lokal](../readiness/71.md)

## Comments

31 Desember 2026 UTC · Lulus lokal. [Hasil dan batas uji](../readiness/71.md). Aktivasi ditahan.
