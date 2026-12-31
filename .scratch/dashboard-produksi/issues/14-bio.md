# 14 · Validasi sebelum aktivasi biometrik

Status: ready-for-human

Prioritas: P0 · Fase 1 · Aktivasi biometrik

Sumber: [Spesifikasi](../spec.md) Q181

Prasyarat: [13](13-device.md), [11](11-prune.md)

## Tujuan dan kondisi

Panduan hardening membedakan retensi bukti dari GPS, audit dan template.

**Tujuan** — Minta laporan validasi akurasi, deteksi penyajian palsu, perangkat, privasi dan penghapusan.

## Lingkup dan batas

Ikuti ADR 0025 dan keputusan privasi per kategori sebelum memproses bukti. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Tanpa persetujuan tertulis fitur tetap mati dan jalur nonbiometrik sah lulus uji.
- [x] Uji bukti sintetis kedaluwarsa, pengecualian resmi dan penolakan akses.
- [ ] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Jeda pemrosesan terdampak, amankan bukti dan tinjau audit sebelum melanjutkan.

## Titik pemeriksaan dan acuan uji

[app/services/media_retention.py](<../../../app/services/media_retention.py>) · [tests/test_biometric_feature_flag.py](<../../../tests/test_biometric_feature_flag.py>) · [app/biometrics](<../../../app/biometrics>)

## Bukti penyelesaian

[Hasil teknis lokal dan formulir laporan validasi](../fase-1/biometrik.md)

## Comments

2026-12-31 · 55 uji lokal lulus. Status ready-for-human dipertahankan. Menunggu laporan akurasi dan deteksi penyajian palsu, perangkat fisik, UAT alternatif serta persetujuan privasi dan hukum. Aktivasi ditahan.
