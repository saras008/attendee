# 09 · Telusuri tindakan sensitif

Status: ready-for-agent

Prioritas: P0 · Fase 1 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q75, Q194

Prasyarat: [02](02-scope.md)

## Tujuan dan kondisi

Audit aplikasi dan log permintaan sudah ada. Cakupan tindakan Q75 perlu dibuktikan.

**Tujuan** — Pisahkan log teknis, keamanan dan bisnis dengan ID korelasi dan penyamaran bidang sensitif.

## Lingkup dan batas

Ikuti ADR 0025 dan keputusan privasi per kategori sebelum memproses bukti. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Ekspor lintas lingkup yang ditolak tercatat tanpa isi dokumen atau token.
- [x] Uji bukti sintetis kedaluwarsa, pengecualian resmi dan penolakan akses.
- [x] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Jeda pemrosesan terdampak, amankan bukti dan tinjau audit sebelum melanjutkan.

## Titik pemeriksaan dan acuan uji

[app/services/audit_service.py](<../../../app/services/audit_service.py>) · [tests/test_phase6_api.py](<../../../tests/test_phase6_api.py>)

## Bukti penyelesaian

[Bukti lokal dan risiko tersisa](../fase-1/audit-sensitif.md)

## Comments

2026-12-31 · Penolakan ekspor, korelasi, redaksi, retensi dan penahanan SOS lulus lokal. Keputusan per kategori menunggu tiket 10.
