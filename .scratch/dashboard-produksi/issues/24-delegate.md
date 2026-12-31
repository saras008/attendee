# 24 · Batasi pelimpahan sementara

Status: ready-for-agent

Prioritas: P1 · Fase 2 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q69-70

Prasyarat: [02](02-scope.md), [09](09-logs.md)

## Tujuan dan kondisi

Backend mengelola beberapa pemberian peran. RLS belum menjadi batas aktif yang terverifikasi.

**Tujuan** — Catat alasan, periode, lingkup, otorisasi dan audit pelimpahan.

## Lingkup dan batas

Pertahankan pemeriksaan server pada setiap organisasi, lokasi dan tindakan. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Setelah batas akhir akses hilang, pelimpahan berantai dan persetujuan sendiri ditolak.
- [x] Uji lintas organisasi, dua peran berbeda dan pencabutan akses saat sesi aktif.
- [x] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Hentikan pemberian baru, pulihkan kebijakan terakhir yang sah dan periksa audit.

## Titik pemeriksaan dan acuan uji

[app/phase6/services.py](<../../../app/phase6/services.py>) · [tests/test_phase6_api.py](<../../../tests/test_phase6_api.py>)

## Bukti penyelesaian

[Bukti lokal, batas dan pemulihan](../fase-2/ruang-kerja.md)

## Comments

2026-12-31 · [Evaluasi dan urutan kerja](../fase-2/persiapan.md) · Uji batas waktu, sesi aktif dan audit pelimpahan.

2026-12-31 · Ringkasan satu lokasi, peninjau independen, pencabutan, batas akhir dan audit teruji. Rilis ditahan.
