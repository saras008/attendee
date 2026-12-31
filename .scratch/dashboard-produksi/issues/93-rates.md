# 93 · Versikan struktur penggajian

Status: ready-for-human

Prioritas: P2 · Fase 9 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q151-154

Prasyarat: [92](92-payready.md), [03](03-roles.md)

## Tujuan dan kondisi

Rekap memasok menit lembur disetujui. Perhitungan nominal lengkap belum terverifikasi.

**Tujuan** — Tentukan lingkup, komponen, rumus dan periode setelah persetujuan kebijakan HR dan Finance.

## Lingkup dan batas

Gunakan ADR 0035 dan contoh perhitungan yang disetujui HR dan Finance. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [ ] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [ ] Dua aturan efektif yang berbenturan menghentikan hitung dengan alasan.
- [ ] Uji selisih, periode terkunci dan pengulangan dengan data sintetis tanpa pembayaran nyata.
- [ ] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Tahan finalisasi dan gunakan prosedur payroll terakhir yang disahkan.

## Titik pemeriksaan dan acuan uji

[app/phase6/report_detail.py](<../../../app/phase6/report_detail.py>) · [tests/test_editions.py](<../../../tests/test_editions.py>)

## Bukti penyelesaian

Belum dilampirkan. Isi versi, lingkungan, langkah dan hasil aktual, tautan bukti tersamarkan, risiko tersisa dan peninjau.

## Comments
