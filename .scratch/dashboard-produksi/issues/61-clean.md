# 61 · Pantau pelaksanaan Cleaning per area

Status: ready-for-agent

Prioritas: P1 · Fase 6 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q90-92

Prasyarat: [54](54-service.md), [38](38-matrix.md)

## Tujuan dan kondisi

Paket pekerjaan berbagi progres dan inspeksi mengacu pada pengiriman checklist.

**Tujuan** — Pertahankan paket bersama dan jadwalkan setiap pengulangan dengan identitas dan tenggat.

## Lingkup dan batas

Versi checklist mengikuti penugasan. Aktivitas Cleaning tidak mengubah absensi. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Dua pelaksanaan berurutan tidak saling menimpa dan tugas malam tetap dapat dibuka.
- [x] Uji paket dua anggota, pengiriman ulang luring dan hari berganti.
- [x] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Hentikan penerapan pola baru dan pertahankan bukti serta progres paket.

## Titik pemeriksaan dan acuan uji

[app/cleaning/service.py](<../../../app/cleaning/service.py>) · [tests/test_cleaning_area_assignments_api.py](<../../../tests/test_cleaning_area_assignments_api.py>) · [.scratch/audit-alur-814/issues/01-cleaning-malam.md](<../../../.scratch/audit-alur-814/issues/01-cleaning-malam.md>)

## Bukti penyelesaian

[Hasil lokal, keterbatasan dan pemulihan](../fase-6/cleaning-61-64.md)

## Comments
