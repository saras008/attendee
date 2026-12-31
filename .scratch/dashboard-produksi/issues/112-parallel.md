# 112 · Bandingkan satu periode payroll

Status: ready-for-human

Prioritas: P0 · Fase 11 · Payroll nominal

Sumber: [Spesifikasi](../spec.md) Q219

Prasyarat: [95](95-paylock.md), [111](111-pilot.md)

## Tujuan dan kondisi

Rekap memasok menit lembur disetujui. Perhitungan nominal lengkap belum terverifikasi.

**Tujuan** — Bandingkan hasil payroll dengan proses lama tanpa pembayaran ganda.

## Lingkup dan batas

Gunakan ADR 0035 dan contoh perhitungan yang disetujui HR dan Finance. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [ ] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [ ] Setiap selisih memiliki penjelasan dan persetujuan HR serta Finance sebelum aktivasi nominal.
- [ ] Uji selisih, periode terkunci dan pengulangan dengan data sintetis tanpa pembayaran nyata.
- [ ] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Tahan finalisasi dan gunakan prosedur payroll terakhir yang disahkan.

## Titik pemeriksaan dan acuan uji

[app/phase6/report_detail.py](<../../../app/phase6/report_detail.py>) · [tests/test_editions.py](<../../../tests/test_editions.py>)

## Bukti penyelesaian

Belum dilampirkan. Isi versi, lingkungan, langkah dan hasil aktual, tautan bukti tersamarkan, risiko tersisa dan peninjau.

## Comments
