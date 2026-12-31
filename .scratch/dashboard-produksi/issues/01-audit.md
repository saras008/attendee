# 01 · Validasi inventaris dan tiket lama

Status: ready-for-agent

Prioritas: P0 · Fase 0 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q1, Q201-204, Q213-215, Q216

Prasyarat: —

## Tujuan dan kondisi

Inventaris statis tersedia pada [audit fitur](../feature-audit.md). Hasil uji lokal dan batas bukti tercatat di bawah.

**Tujuan** — Petakan status per rute dan reproduksi sepuluh temuan audit lama sebelum mengubah kode.

## Lingkup dan batas

Periksa semua aspek Q203 dan tautkan sepuluh tiket terdahulu. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Isi 14 aspek untuk semua 37 rute dengan bukti atau catatan penghambat. Catat hasil reproduksi untuk masing-masing dari 10 tiket lama.
- [x] Tautan tinjauan yang sudah diperbaiki ditandai dengan bukti regresi, tanpa tiket perbaikan ganda.
- [x] Uji peran sah dan terlarang per rute serta temuan yang tidak lagi dapat direproduksi.
- [x] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Tandai ulang status belum diverifikasi jika bukti tidak sesuai versi.

## Titik pemeriksaan dan acuan uji

[AGENTS.md](<../../../AGENTS.md>) · [.scratch/audit-alur-814/spec.md](<../../../.scratch/audit-alur-814/spec.md>) · [.scratch/audit-alur-814/issues/06-pengumuman.md](<../../../.scratch/audit-alur-814/issues/06-pengumuman.md>) · [.scratch/audit-alur-814/issues/07-lokasi-pengumuman.md](<../../../.scratch/audit-alur-814/issues/07-lokasi-pengumuman.md>)

## Bukti penyelesaian

[Verifikasi akhir](../audit-01/verifikasi.md) · [Laporan dan langkah reproduksi](../audit-01/hasil.md) · [Peran](../audit-01/rute.md) · [Regresi](../audit-01/regresi.md) · [Pengujian](../audit-01/pengujian.md)

## Comments

2026-12-31 · 253 navigasi. Dua temuan P0. Verifikasi awal mencakup 10 kasus lama, sebagian melalui uji komponen. Masih perlu akses positif khusus, skenario lintas lingkup dan tinjauan hasil. Rilis ditahan.

2026-12-31 · [Uji ulang 01](../audit-01/verifikasi.md) · Inventaris, reproduksi dan pemeriksaan akses selesai sesuai batas audit. Uji lokal kedua P0 lulus. Sel B mencatat penghambat bukti lanjutan. Peninjauan manusia dan rilis belum disahkan.
