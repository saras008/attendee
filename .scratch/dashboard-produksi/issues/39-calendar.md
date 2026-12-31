# 39 · Sunting kalender draf

Status: ready-for-agent

Prioritas: P1 · Fase 4 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q33-35

Prasyarat: [38](38-matrix.md), [16](16-table.md)

## Tujuan dan kondisi

Matriks mingguan memisahkan draf dari jadwal terbit. Pengisian otomatis mengisi sel kosong.

**Tujuan** — Sediakan tampilan periode dan tim, drag-and-drop, salin, seleksi, undo serta hitungan kebutuhan.

## Lingkup dan batas

Gunakan template lokasi ADR 0019 dan pertahankan versi terbit sampai revisi sah. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Membatalkan tempel mengembalikan sel dan jam draf tanpa mengubah jadwal terbit.
- [x] Uji tim lain di lokasi sama serta shift malam dan perubahan setelah persetujuan.
- [x] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Tahan publikasi dan pertahankan versi terbit terakhir.

## Titik pemeriksaan dan acuan uji

[app/schedules/matrix_api.py](<../../../app/schedules/matrix_api.py>) · [tests/test_shift_matrix_api.py](<../../../tests/test_shift_matrix_api.py>)

## Bukti penyelesaian

[Bukti lokal dan pemulihan](../fase-4/matriks-38-41.md)

## Comments

2026-12-31 · [Verifikasi awal Fase 4](../fase-4/matriks-38-41.md) lulus lokal. Pilot dan produksi ditahan.
