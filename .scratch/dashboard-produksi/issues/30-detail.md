# 30 · Lengkapi tampilan Kehadiran

Status: ready-for-agent

Prioritas: P1 · Fase 3 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q19-22

Prasyarat: [28](28-attendance.md), [16](16-table.md)

## Tujuan dan kondisi

Kehadiran & Shift menampilkan detail dan mengarahkan tinjauan tertentu ke mobile.

**Tujuan** — Sediakan matriks bulanan, filter, panel kronologi dan bukti sesuai hak.

## Lingkup dan batas

Ikuti ADR 0006, 0013, 0015 dan 0030. Pertahankan nilai asli dan tanggal bertugas. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Sel dua shift membuka kedua penugasan tanpa menampilkan skor internal atau foto tanpa izin.
- [x] Uji shift malam, pengiriman ganda dan keputusan bersamaan atas versi lama.
- [x] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Tahan keputusan baru dan pulihkan tampilan versi sah tanpa menghapus riwayat.

## Titik pemeriksaan dan acuan uji

[app/attendance/api.py](<../../../app/attendance/api.py>) · [tests/test_attendance_api.py](<../../../tests/test_attendance_api.py>) · [frontend/src/app/(portal)/attendance/live/page.tsx](<../../../frontend/src/app/(portal)/attendance/live/page.tsx>)

## Bukti penyelesaian

[Bukti lokal dan pemulihan](../fase-3/gelombang-28-36.md)

## Comments

2026-12-31 · [Verifikasi gabungan](../fase-3/gelombang-28-36.md) lulus lokal. Pilot dan produksi ditahan.
