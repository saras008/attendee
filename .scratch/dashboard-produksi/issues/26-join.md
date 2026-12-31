# 26 · Verifikasi kesiapan bekerja

Status: ready-for-agent

Prioritas: P0 · Fase 2 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q71, Q73

Prasyarat: [20](20-account.md), [22](22-placement.md), [13](13-device.md)

## Tujuan dan kondisi

Profil, status dan lokasi dikelola terpisah dari akun dan sesi.

**Tujuan** — Terapkan checklist layanan dan periode kerja baru untuk karyawan kembali.

## Lingkup dan batas

Ikuti ADR 0032. Jabatan dan penempatan tidak otomatis memberi kewenangan. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Identitas lama dipertahankan tanpa memulihkan peran lama atau menggandakan masa kerja.
- [x] Uji perubahan efektif lintas bulan dan kegagalan sebagian saat menyimpan.
- [x] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Bekukan perubahan baru dan rekonsiliasi riwayat tanpa mengaktifkan akses lama.

## Titik pemeriksaan dan acuan uji

[app/services/employee_service.py](<../../../app/services/employee_service.py>) · [tests/test_employees.py](<../../../tests/test_employees.py>)

## Bukti penyelesaian

[Verifikasi dan pemulihan](../fase-2/siklus-akses.md)

## Comments

2026-12-31 · Pengujian lokal lulus. Pilot dan produksi ditahan.
