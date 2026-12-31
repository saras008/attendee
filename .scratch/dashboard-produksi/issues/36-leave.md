# 36 · Validasi izin dan cuti lintas periode

Status: ready-for-agent

Prioritas: P0 · Fase 3 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q23, Q31, Q206

Prasyarat: [28](28-attendance.md)

## Tujuan dan kondisi

Audit lama mencatat risiko pembatalan lintas zona dan alokasi kuota tahunan.

**Tujuan** — Uji pengajuan, pembatalan, saldo, zona lokasi dan dampak pada kewajiban hadir.

## Lingkup dan batas

Jangan tetapkan alpa saat tinjauan masih berjalan. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Cuti lintas tahun dialokasikan sesuai periode dan kebutuhan lokasi tidak berkurang.
- [x] Uji dua zona lokasi, pergantian hari dan pengulangan permintaan.
- [x] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Jeda pengulangan otomatis dan rekonsiliasi pengajuan tertunda.

## Titik pemeriksaan dan acuan uji

[app/leave](<../../../app/leave>) · [tests/test_leave_api.py](<../../../tests/test_leave_api.py>) · [.scratch/audit-alur-814/issues/03-cuti-terpotong.md](<../../../.scratch/audit-alur-814/issues/03-cuti-terpotong.md>) · [.scratch/audit-alur-814/issues/09-zona-cuti.md](<../../../.scratch/audit-alur-814/issues/09-zona-cuti.md>) · [.scratch/audit-alur-814/issues/10-kuota-tahunan.md](<../../../.scratch/audit-alur-814/issues/10-kuota-tahunan.md>)

## Bukti penyelesaian

[Bukti lokal dan pemulihan](../fase-3/gelombang-28-36.md)

## Comments

2026-12-31 · [Persiapan Fase 3](../fase-3/persiapan.md) · Uji awal mencakup saldo lintas tahun dan pembatalan. Verifikasi kebutuhan lokasi dan tanggal bertugas setelah 28.

2026-12-31 · [Verifikasi gabungan](../fase-3/gelombang-28-36.md) lulus lokal. Pilot dan produksi ditahan.
