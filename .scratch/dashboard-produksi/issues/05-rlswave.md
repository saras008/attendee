# 05 · Perluas RLS per kelompok data

Status: ready-for-agent

Prioritas: P1 · Fase 1 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q177

Prasyarat: [04](04-rls.md)

## Tujuan dan kondisi

Backend mengelola beberapa pemberian peran. RLS belum menjadi batas aktif yang terverifikasi.

**Tujuan** — Inventarisasi kebijakan tabel tersisa dan ulangi verifikasi per gelombang sebelum aktivasi.

## Lingkup dan batas

Pertahankan pemeriksaan server pada setiap organisasi, lokasi dan tindakan. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Setiap tabel punya bukti isolasi atau pengecualian terdokumentasi dan rollback teruji.
- [x] Uji lintas organisasi, dua peran berbeda dan pencabutan akses saat sesi aktif.
- [x] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Hentikan pemberian baru, pulihkan kebijakan terakhir yang sah dan periksa audit.

## Titik pemeriksaan dan acuan uji

[app/phase6/services.py](<../../../app/phase6/services.py>) · [tests/test_phase6_api.py](<../../../tests/test_phase6_api.py>)

## Bukti penyelesaian

[Bukti lokal dan risiko tersisa](../fase-1/gelombang-rls.md)

## Comments

2026-12-31 · Inventaris 111 tabel dan dua gelombang migrasi lulus lokal. Pengecualian tetap memerlukan pemeriksaan DBA.

1 Januari 2027 WIB · [Pengamanan API dan PostgreSQL Gelombang 4](../readiness/w4-compose.md). Status rilis tetap ditahan.
