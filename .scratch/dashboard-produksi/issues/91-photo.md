# 91 · Verifikasi rekap berfoto ADR 0026

Status: needs-triage

Prioritas: P1 · Fase 8 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q125, Q148

Prasyarat: [87](87-export.md), [68](68-period.md), [10](10-privacy.md)

## Tujuan dan kondisi

Tersedia laporan, ekspor dan edisi dengan penguncian. Jalur berfoto memiliki aturan tersendiri.

**Tujuan** — Uji draf, bukti hilang, batas PDF dan ZIP, enkripsi, izin kontrak serta audit.

## Lingkup dan batas

Ikuti ADR 0005 dan 0026. Bedakan izin baca dan unduh. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [ ] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [ ] Pemilihan campuran tidak memasukkan data kontrak tanpa izin ke ringkasan atau arsip.
- [ ] Uji data lintas periode dan pencabutan hak setelah pekerjaan dimulai.
- [ ] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Tahan publikasi dan pertahankan versi resmi serta audit sebelumnya.

## Titik pemeriksaan dan acuan uji

[app/phase6/reports.py](<../../../app/phase6/reports.py>) · [tests/test_reports_api.py](<../../../tests/test_reports_api.py>) · [app/phase6/photos](<../../../app/phase6/photos>) · [tests/test_photo_exports.py](<../../../tests/test_photo_exports.py>) · [.scratch/rekap-berfoto/spec.md](<../../../.scratch/rekap-berfoto/spec.md>) · [.scratch/watermark-foto/spec.md](<../../../.scratch/watermark-foto/spec.md>)

## Bukti penyelesaian

Belum dilampirkan. Isi versi, lingkungan, langkah dan hasil aktual, tautan bukti tersamarkan, risiko tersisa dan peninjau.

## Comments
