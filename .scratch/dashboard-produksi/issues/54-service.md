# 54 · Batasi dashboard per layanan

Status: needs-triage

Prioritas: P0 · Fase 6 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q4, Q12, Q76-78

Prasyarat: [02](02-scope.md), [47](47-dash.md)

## Tujuan dan kondisi

Ringkasan memuat data langsung, antrean dan tren dalam siklus terpisah.

**Tujuan** — Saring modul dan indikator di server berdasarkan layanan, kontrak aktif dan lingkup.

## Lingkup dan batas

Gunakan definisi pemenuhan ADR 0002 dan pembaruan terpisah ADR 0029. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [ ] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [ ] Akun Cleaning tidak melihat atau mengambil data Security dan sumber belum aktif tidak tampil nol.
- [ ] Uji satu sumber gagal dan pergantian filter saat permintaan belum selesai.
- [ ] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Nonaktifkan tampilan baru dan pertahankan peringatan aktif.

## Titik pemeriksaan dan acuan uji

[app/phase6/dashboard_summary.py](<../../../app/phase6/dashboard_summary.py>) · [tests/test_dashboard_summary_round1.py](<../../../tests/test_dashboard_summary_round1.py>)

## Bukti penyelesaian

Belum dilampirkan. Isi versi, lingkungan, langkah dan hasil aktual, tautan bukti tersamarkan, risiko tersisa dan peninjau.

## Comments
