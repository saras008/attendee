# 65 · Pisahkan mode Driver dan kapasitas

Status: needs-triage

Prioritas: P0 · Fase 6 · Driver outsourcing

Sumber: [Spesifikasi](../spec.md) Q97-99

Prasyarat: [54](54-service.md), [22](22-placement.md), [23](23-skill.md)

## Tujuan dan kondisi

Panduan Driver membatasi uji pada data sintetis sampai seluruh P0 lulus.

**Tujuan** — Jalankan pemeriksaan penempatan P0 Driver, eksklusivitas klien dan indikator outsourcing.

## Lingkup dan batas

Ikuti ADR 0023 dan docs/driver-rollout.md. Satu klien aktif, tanpa pool cadangan. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [ ] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [ ] Sepuluh posisi dengan sembilan terisi dan satu sakit menunjukkan satu kosong dan delapan hadir tanpa data perjalanan.
- [ ] Uji organisasi kontrol dan transaksi lama yang belum selesai.
- [ ] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Hentikan perluasan. Jangan mengandalkan sakelar balik. Ikuti pemulihan yang teruji.

## Titik pemeriksaan dan acuan uji

[app/driver/outsourcing.py](<../../../app/driver/outsourcing.py>) · [tests/test_driver_outsourcing.py](<../../../tests/test_driver_outsourcing.py>)

## Bukti penyelesaian

Belum dilampirkan. Isi versi, lingkungan, langkah dan hasil aktual, tautan bukti tersamarkan, risiko tersisa dan peninjau.

## Comments
