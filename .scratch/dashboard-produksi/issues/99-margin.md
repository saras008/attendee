# 99 · Hitung margin per kontrak

Status: needs-triage

Prioritas: P3 · Fase 13 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q171

Prasyarat: [98](98-receivable.md), [95](95-paylock.md)

## Tujuan dan kondisi

Billing memperkirakan alpa dari Senin–Jumat dan membentuk jadwal dari hasil kehadiran.

**Tujuan** — Bandingkan pendapatan dan biaya terverifikasi dengan anggaran serta label estimasi.

## Lingkup dan batas

Ikuti ADR 0035. Tagihan harus bersumber dari kontrak efektif dan realisasi. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [ ] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [ ] Data biaya parsial tidak dapat ditampilkan sebagai laba bersih.
- [ ] Uji shift Minggu, perubahan tarif tengah periode dan pengiriman ganda tanpa invoice nyata.
- [ ] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Tahan distribusi, rekonsiliasi selisih dan pertahankan versi final sebelumnya.

## Titik pemeriksaan dan acuan uji

[app/billing/service.py](<../../../app/billing/service.py>) · [tests/test_client_portal.py](<../../../tests/test_client_portal.py>)

## Bukti penyelesaian

Belum dilampirkan. Isi versi, lingkungan, langkah dan hasil aktual, tautan bukti tersamarkan, risiko tersisa dan peninjau.

## Comments
