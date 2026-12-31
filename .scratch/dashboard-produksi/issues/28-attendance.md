# 28 · Selaraskan catatan per penugasan

Status: ready-for-agent

Prioritas: P0 · Fase 3 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q19-22, Q40, Q146

Prasyarat: [22](22-placement.md)

## Tujuan dan kondisi

Kehadiran & Shift menampilkan detail dan mengarahkan tinjauan tertentu ke mobile.

**Tujuan** — Uji identitas penugasan dan tanggal bertugas pada masuk, pulang, tabel dan matriks.

## Lingkup dan batas

Ikuti ADR 0006, 0013, 0015 dan 0030. Pertahankan nilai asli dan tanggal bertugas. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Dua shift berurutan menghasilkan dua catatan satu personel dan shift malam tetap pada tanggal awal.
- [x] Uji shift malam, pengiriman ganda dan keputusan bersamaan atas versi lama.
- [x] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Tahan keputusan baru dan pulihkan tampilan versi sah tanpa menghapus riwayat.

## Titik pemeriksaan dan acuan uji

[app/attendance/api.py](<../../../app/attendance/api.py>) · [tests/test_attendance_api.py](<../../../tests/test_attendance_api.py>) · [.scratch/audit-alur-814/issues/04-absensi-aktif.md](<../../../.scratch/audit-alur-814/issues/04-absensi-aktif.md>)

## Bukti penyelesaian

[Bukti parsial, batas pengujian dan pemulihan](../fase-3/penugasan-28.md).

## Comments

2026-12-31 · [Persiapan Fase 3](../fase-3/persiapan.md) · Prasyarat 22 lulus lokal. Mulai dengan pasangan penugasan, tanggal bertugas dan isolasi organisasi. Belum ada bukti kelulusan penuh.

2026-12-31 · Putaran paralel pertama mencakup API, tampilan dan ringkasan. Tetap terbuka untuk matriks, mutasi dan konflik keputusan.

2026-12-31 · [Verifikasi gabungan](../fase-3/gelombang-28-36.md) lulus lokal. Pilot dan produksi ditahan.
