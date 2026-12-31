# 29 · Validasi kebijakan efektif

Status: ready-for-agent

Prioritas: P0 · Fase 3 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q23, Q24, Q51

Prasyarat: [28](28-attendance.md)

## Tujuan dan kondisi

Kehadiran & Shift menampilkan detail dan mengarahkan tinjauan tertentu ke mobile.

**Tujuan** — Pastikan toleransi, lokasi, jendela waktu dan aturan darurat tertaut ke kebijakan awal shift.

## Lingkup dan batas

Ikuti ADR 0006, 0013, 0015 dan 0030. Pertahankan nilai asli dan tanggal bertugas. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Perubahan kebijakan tengah shift tidak mengubah hasil lama dan izin tidak menghasilkan alpa.
- [x] Uji shift malam, pengiriman ganda dan keputusan bersamaan atas versi lama.
- [x] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Tahan keputusan baru dan pulihkan tampilan versi sah tanpa menghapus riwayat.

## Titik pemeriksaan dan acuan uji

[app/attendance/api.py](<../../../app/attendance/api.py>) · [tests/test_attendance_api.py](<../../../tests/test_attendance_api.py>) · [app/attendance/policies_api.py](<../../../app/attendance/policies_api.py>) · [tests/test_policy_runtime.py](<../../../tests/test_policy_runtime.py>)

## Bukti penyelesaian

[Bukti lokal dan pemulihan](../fase-3/gelombang-28-36.md)

## Comments

2026-12-31 · [Persiapan Fase 3](../fase-3/persiapan.md) · Uji kebijakan memerlukan penugasan eksplisit. Pertahankan penolakan tanpa jadwal dan uji terpisah perubahan tengah shift setelah 28.

2026-12-31 · [Verifikasi gabungan](../fase-3/gelombang-28-36.md) lulus lokal. Pilot dan produksi ditahan.
