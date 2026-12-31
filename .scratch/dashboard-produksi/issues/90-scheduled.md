# 90 · Jadwalkan distribusi laporan

Status: needs-triage

Prioritas: P2 · Fase 8 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q108, Q143-145

Prasyarat: [87](87-export.md), [89](89-worker.md)

## Tujuan dan kondisi

Tersedia laporan, ekspor dan edisi dengan penguncian. Jalur berfoto memiliki aturan tersendiri.

**Tujuan** — Atur format ZIP, cetak, API dan jadwal penerima sesuai layanan dan periode.

## Lingkup dan batas

Ikuti ADR 0005 dan 0026. Bedakan izin baca dan unduh. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [ ] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [ ] Pengiriman berulang tidak menggandakan rekap dan rekap berfoto tetap mengikuti jalur manual.
- [ ] Uji data lintas periode dan pencabutan hak setelah pekerjaan dimulai.
- [ ] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Tahan publikasi dan pertahankan versi resmi serta audit sebelumnya.

## Titik pemeriksaan dan acuan uji

[app/phase6/reports.py](<../../../app/phase6/reports.py>) · [tests/test_reports_api.py](<../../../tests/test_reports_api.py>)

## Bukti penyelesaian

Belum dilampirkan. Isi versi, lingkungan, langkah dan hasil aktual, tautan bukti tersamarkan, risiko tersisa dan peninjau.

## Comments
