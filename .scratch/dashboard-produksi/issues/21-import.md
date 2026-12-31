# 21 · Impor karyawan dengan pratinjau

Status: ready-for-agent

Prioritas: P1 · Fase 2 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q59

Prasyarat: [19](19-people.md)

## Tujuan dan kondisi

Layanan impor sudah ada. Perlu uji pengulangan parsial dan perbandingan sebelum konfirmasi.

**Tujuan** — Tampilkan perbedaan, konflik dan hasil per baris serta ekspor kegagalan.

## Lingkup dan batas

Ikuti ADR 0032. Jabatan dan penempatan tidak otomatis memberi kewenangan. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Unggah ulang hanya baris gagal tidak mengubah baris sukses sebelumnya.
- [x] Uji perubahan efektif lintas bulan dan kegagalan sebagian saat menyimpan.
- [x] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Bekukan perubahan baru dan rekonsiliasi riwayat tanpa mengaktifkan akses lama.

## Titik pemeriksaan dan acuan uji

[app/services/employee_import_service.py](<../../../app/services/employee_import_service.py>) · [tests/test_imports.py](<../../../tests/test_imports.py>)

## Bukti penyelesaian

[Bukti lokal, batas penerapan dan pemulihan](../fase-2/struktur-impor-kompetensi.md)

## Comments

2026-12-31 · Pemeriksaan lokal lulus. Pilot dan produksi ditahan.
