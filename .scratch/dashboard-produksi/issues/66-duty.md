# 66 · Verifikasi hari kerja Driver

Status: needs-triage

Prioritas: P0 · Fase 6 · Driver outsourcing

Sumber: [Spesifikasi](../spec.md) Q100-101

Prasyarat: [65](65-driver.md), [46](46-overtime.md)

## Tujuan dan kondisi

Panduan Driver membatasi uji pada data sintetis sampai seluruh P0 lulus.

**Tujuan** — Uji kesiapan, SIM, standby, pengingat, lembur PIC dan batas perpindahan pada perangkat uji.

## Lingkup dan batas

Ikuti ADR 0023 dan docs/driver-rollout.md. Satu klien aktif, tanpa pool cadangan. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [ ] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [ ] Standby siap kerja dihitung sekali dan kontrak berakhir tidak memberhentikan personel.
- [ ] Uji organisasi kontrol dan transaksi lama yang belum selesai.
- [ ] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Hentikan perluasan. Jangan mengandalkan sakelar balik. Ikuti pemulihan yang teruji.

## Titik pemeriksaan dan acuan uji

[app/driver/outsourcing.py](<../../../app/driver/outsourcing.py>) · [tests/test_driver_outsourcing.py](<../../../tests/test_driver_outsourcing.py>)

## Bukti penyelesaian

Belum dilampirkan. Isi versi, lingkungan, langkah dan hasil aktual, tautan bukti tersamarkan, risiko tersisa dan peninjau.

## Comments
