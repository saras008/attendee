# 10 · Tetapkan retensi per kategori

Status: ready-for-human

Prioritas: P0 · Fase 1 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q182-183

Prasyarat: [09](09-logs.md)

## Tujuan dan kondisi

Panduan hardening membedakan retensi bukti dari GPS, audit dan template.

**Tujuan** — Dokumentasikan dasar, masa simpan, pengecualian dan penanggung jawab per kelas data untuk persetujuan privasi.

## Lingkup dan batas

Ikuti ADR 0025 dan keputusan privasi per kategori sebelum memproses bukti. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [ ] Setiap kelas termasuk GPS, audit, biometrik dan backup punya keputusan tertulis sebelum diaktifkan.
- [ ] Uji bukti sintetis kedaluwarsa, pengecualian resmi dan penolakan akses.
- [ ] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Jeda pemrosesan terdampak, amankan bukti dan tinjau audit sebelum melanjutkan.

## Titik pemeriksaan dan acuan uji

[app/services/media_retention.py](<../../../app/services/media_retention.py>) · [tests/test_biometric_feature_flag.py](<../../../tests/test_biometric_feature_flag.py>)

## Bukti penyelesaian

[Bukti lokal dan syarat aktivasi](../fase-1/retensi.md)

## Comments

2026-12-31 · Draf 19 kategori dan 24 uji lokal tersedia. Keputusan per kelas dan pengecualian hukum lintas modul menunggu pemilik proses, privasi dan hukum. Tidak ada aktivasi.
