# 11 · Verifikasi pembersihan data

Status: ready-for-agent

Prioritas: P0 · Fase 1 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q182

Prasyarat: [10](10-privacy.md)

## Tujuan dan kondisi

Panduan hardening membedakan retensi bukti dari GPS, audit dan template.

**Tujuan** — Uji kedaluwarsa objek, metadata dan penanganan pengecualian resmi termasuk hasil restore.

## Lingkup dan batas

Ikuti ADR 0025 dan keputusan privasi per kategori sebelum memproses bukti. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Foto melewati batas yang berlaku dibersihkan, kegagalan tercatat dan pengecualian sah dipertahankan.
- [x] Uji bukti sintetis kedaluwarsa, pengecualian resmi dan penolakan akses.
- [x] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Jeda pemrosesan terdampak, amankan bukti dan tinjau audit sebelum melanjutkan.

## Titik pemeriksaan dan acuan uji

[app/services/media_retention.py](<../../../app/services/media_retention.py>) · [tests/test_biometric_feature_flag.py](<../../../tests/test_biometric_feature_flag.py>)

## Bukti penyelesaian

[Bukti dan batas uji lokal](../fase-1/pembersihan.md)

## Comments

2026-12-31 · Verifikasi sintetis lokal. Persetujuan tiket 10 dan pemulihan lengkap masih diperlukan sebelum aktivasi.
