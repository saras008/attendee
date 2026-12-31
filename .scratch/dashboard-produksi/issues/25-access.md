# 25 · Tinjau akses efektif

Status: ready-for-agent

Prioritas: P0 · Fase 2 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q68, Q70, Q74

Prasyarat: [20](20-account.md), [22](22-placement.md)

## Tujuan dan kondisi

Backend mengelola beberapa pemberian peran. RLS belum menjadi batas aktif yang terverifikasi.

**Tujuan** — Bandingkan hak lama dan baru serta laporkan harian akses lama, kedaluwarsa, sensitif dan konflik.

## Lingkup dan batas

Pertahankan pemeriksaan server pada setiap organisasi, lokasi dan tindakan. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Mutasi tidak menyisakan akses lokasi lama tanpa dasar pemberian lain yang sah.
- [x] Uji lintas organisasi, dua peran berbeda dan pencabutan akses saat sesi aktif.
- [x] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Hentikan pemberian baru, pulihkan kebijakan terakhir yang sah dan periksa audit.

## Titik pemeriksaan dan acuan uji

[app/phase6/services.py](<../../../app/phase6/services.py>) · [tests/test_phase6_api.py](<../../../tests/test_phase6_api.py>)

## Bukti penyelesaian

[Verifikasi dan pemulihan](../fase-2/siklus-akses.md)

## Comments

2026-12-31 · Pengujian lokal lulus. Pilot dan produksi ditahan.
