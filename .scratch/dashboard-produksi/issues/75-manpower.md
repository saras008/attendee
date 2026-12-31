# 75 · Ukur hasil Manpower terverifikasi

Status: needs-triage

Prioritas: P1 · Fase 6 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q102-105

Prasyarat: [54](54-service.md)

## Tujuan dan kondisi

Laporan Manpower masih menampilkan placeholder produktivitas.

**Tujuan** — Tetapkan target individu atau tim, satuan, hasil diterima dan kendala.

## Lingkup dan batas

Bandingkan hanya unit dan kondisi kerja sepadan. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [ ] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [ ] 950 dilaporkan dengan 10 ditolak dari target 1000 menghasilkan 94 persen setelah sisanya diterima.
- [ ] Uji target nol, hasil ditolak dan koreksi tim.
- [ ] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Sembunyikan indikator jika sumber verifikasi gagal.

## Titik pemeriksaan dan acuan uji

[frontend/src/app/(portal)/reports/operations.tsx](<../../../frontend/src/app/(portal)/reports/operations.tsx>) · [tests/test_reports_api.py](<../../../tests/test_reports_api.py>)

## Bukti penyelesaian

Belum dilampirkan. Isi versi, lingkungan, langkah dan hasil aktual, tautan bukti tersamarkan, risiko tersisa dan peninjau.

## Comments
