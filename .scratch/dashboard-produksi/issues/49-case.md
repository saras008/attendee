# 49 · Tindak lanjuti masalah operasional

Status: ready-for-agent

Prioritas: P0 · Fase 5 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q13-15, Q42, Q78

Prasyarat: [47](47-dash.md), [42](42-publish.md)

## Tujuan dan kondisi

Ringkasan memuat data langsung, antrean dan tren dalam siklus terpisah.

**Tujuan** — Satukan prioritas, pemilik, verifikasi, buka kembali dan eskalasi bertingkat sesuai lokasi.

## Lingkup dan batas

Gunakan definisi pemenuhan ADR 0002 dan pembaruan terpisah ADR 0029. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Kekurangan yang sama tidak menghasilkan tiket ganda dan tanpa respons 15 menit diteruskan satu kali.
- [x] Uji satu sumber gagal dan pergantian filter saat permintaan belum selesai.
- [x] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Nonaktifkan tampilan baru dan pertahankan peringatan aktif.

## Titik pemeriksaan dan acuan uji

[app/phase6/dashboard_summary.py](<../../../app/phase6/dashboard_summary.py>) · [tests/test_dashboard_summary_round1.py](<../../../tests/test_dashboard_summary_round1.py>)

## Bukti penyelesaian

[Bukti lokal dan pemulihan](../fase-5/49-case.md)

## Comments

Enam uji terfokus lulus lokal. Pilot serta produksi tetap ditahan.
