# 45 · Kelola tukar shift mobile

Status: ready-for-agent

Prioritas: P1 · Fase 4 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q48

Prasyarat: [42](42-publish.md)

## Tujuan dan kondisi

Matriks mingguan memisahkan draf dari jadwal terbit. Pengisian otomatis mengisi sel kosong.

**Tujuan** — Periksa kesediaan kedua pihak dan validasi ulang saat supervisor menerbitkan revisi.

## Lingkup dan batas

Gunakan template lokasi ADR 0019 dan pertahankan versi terbit sampai revisi sah. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Bentrok baru sebelum persetujuan membatalkan pertukaran dan jadwal lama tetap sah.
- [x] Uji tim lain di lokasi sama serta shift malam dan perubahan setelah persetujuan.
- [x] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Tahan publikasi dan pertahankan versi terbit terakhir.

## Titik pemeriksaan dan acuan uji

[app/schedules/matrix_api.py](<../../../app/schedules/matrix_api.py>) · [tests/test_shift_matrix_api.py](<../../../tests/test_shift_matrix_api.py>)

## Bukti penyelesaian

[Bukti lokal dan pemulihan](../fase-4/operasional-42-46.md)

## Comments

2026-12-31 · [Verifikasi akhir Fase 4](../fase-4/operasional-42-46.md) lulus lokal. Pilot dan produksi ditahan.
