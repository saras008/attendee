# 40 · Validasi rotasi dan jendela tugas

Status: ready-for-agent

Prioritas: P1 · Fase 4 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q36, Q38, Q40

Prasyarat: [38](38-matrix.md), [23](23-skill.md)

## Tujuan dan kondisi

Matriks mingguan memisahkan draf dari jadwal terbit. Pengisian otomatis mengisi sel kosong.

**Tujuan** — Periksa siklus, kompetensi, istirahat, perjalanan dan bentrok lintas hari.

## Lingkup dan batas

Gunakan template lokasi ADR 0019 dan pertahankan versi terbit sampai revisi sah. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Shift malam yang bertabrakan dengan jadwal esok ditolak dan hari libur tetap kosong.
- [x] Uji tim lain di lokasi sama serta shift malam dan perubahan setelah persetujuan.
- [x] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Tahan publikasi dan pertahankan versi terbit terakhir.

## Titik pemeriksaan dan acuan uji

[app/schedules/matrix_api.py](<../../../app/schedules/matrix_api.py>) · [tests/test_shift_matrix_api.py](<../../../tests/test_shift_matrix_api.py>) · [app/schedules/services/schedule_service.py](<../../../app/schedules/services/schedule_service.py>)

## Bukti penyelesaian

[Bukti lokal dan pemulihan](../fase-4/matriks-38-41.md)

## Comments

2026-12-31 · [Verifikasi awal Fase 4](../fase-4/matriks-38-41.md) lulus lokal. Pilot dan produksi ditahan.
