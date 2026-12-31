# 23 · Kelola kompetensi dan kedaluwarsa

Status: ready-for-agent

Prioritas: P1 · Fase 2 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q63-64

Prasyarat: [19](19-people.md)

## Tujuan dan kondisi

Profil, status dan lokasi dikelola terpisah dari akun dan sesi.

**Tujuan** — Bedakan persyaratan wajib dan tambahan serta pengingat dokumen per pekerjaan.

## Lingkup dan batas

Ikuti ADR 0032. Jabatan dan penempatan tidak otomatis memberi kewenangan. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] SIM yang kedaluwarsa memblokir tugas wajib SIM tanpa mengungkap nomor dokumen ke klien.
- [x] Uji perubahan efektif lintas bulan dan kegagalan sebagian saat menyimpan.
- [x] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Bekukan perubahan baru dan rekonsiliasi riwayat tanpa mengaktifkan akses lama.

## Titik pemeriksaan dan acuan uji

[app/services/employee_service.py](<../../../app/services/employee_service.py>) · [tests/test_employees.py](<../../../tests/test_employees.py>)

## Bukti penyelesaian

[Bukti lokal, batas penerapan dan pemulihan](../fase-2/struktur-impor-kompetensi.md)

## Comments

2026-12-31 · Pemeriksaan lokal lulus. Pilot dan produksi ditahan.
