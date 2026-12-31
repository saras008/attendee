# 32 · Tinjau dan koreksi di web

Status: ready-for-agent

Prioritas: P0 · Fase 3 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q26-28, Q51

Prasyarat: [29](29-policy.md), [08](08-dual.md)

## Tujuan dan kondisi

Kehadiran & Shift menampilkan detail dan mengarahkan tinjauan tertentu ke mobile.

**Tujuan** — Gunakan aturan mobile pada antrean terpisah, simpan nilai asli dan revisi per penugasan.

## Lingkup dan batas

Ikuti ADR 0006, 0013, 0015 dan 0030. Pertahankan nilai asli dan tanggal bertugas. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Supervisor melengkapi pulang kosong dengan bukti, perubahan waktu tercatat membutuhkan HR independen.
- [x] Uji shift malam, pengiriman ganda dan keputusan bersamaan atas versi lama.
- [x] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Tahan keputusan baru dan pulihkan tampilan versi sah tanpa menghapus riwayat.

## Titik pemeriksaan dan acuan uji

[app/attendance/api.py](<../../../app/attendance/api.py>) · [tests/test_attendance_api.py](<../../../tests/test_attendance_api.py>) · [frontend/src/app/(portal)/attendance/live/attendance-detail-dialog.tsx](<../../../frontend/src/app/(portal)/attendance/live/attendance-detail-dialog.tsx>) · [.scratch/audit-alur-814/issues/02-review-absensi.md](<../../../.scratch/audit-alur-814/issues/02-review-absensi.md>) · [.scratch/audit-alur-814/issues/05-antrean-absensi.md](<../../../.scratch/audit-alur-814/issues/05-antrean-absensi.md>)

## Bukti penyelesaian

[Bukti lokal dan pemulihan](../fase-3/gelombang-31-37.md)

## Comments

2026-12-31 · [Verifikasi gelombang kedua](../fase-3/gelombang-31-37.md) lulus lokal. Pilot dan produksi ditahan.
