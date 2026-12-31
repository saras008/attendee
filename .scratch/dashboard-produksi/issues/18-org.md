# 18 · Pisahkan struktur dan pengawasan

Status: ready-for-agent

Prioritas: P1 · Fase 2 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q52-54, Q65

Prasyarat: [02](02-scope.md)

## Tujuan dan kondisi

Profil, status dan lokasi dikelola terpisah dari akun dan sesi.

**Tujuan** — Kelola wilayah opsional, divisi, jabatan dan hubungan pengawasan tanpa pewarisan hak otomatis.

## Lingkup dan batas

Ikuti ADR 0032. Jabatan dan penempatan tidak otomatis memberi kewenangan. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Siklus atasan A ke B ke A ditolak dan promosi tidak membuka hak sensitif.
- [x] Uji perubahan efektif lintas bulan dan kegagalan sebagian saat menyimpan.
- [x] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Bekukan perubahan baru dan rekonsiliasi riwayat tanpa mengaktifkan akses lama.

## Titik pemeriksaan dan acuan uji

[app/services/employee_service.py](<../../../app/services/employee_service.py>) · [tests/test_employees.py](<../../../tests/test_employees.py>)

## Bukti penyelesaian

[Bukti lokal, batas penerapan dan pemulihan](../fase-2/struktur-impor-kompetensi.md)

## Comments

2026-12-31 · [Evaluasi dan urutan kerja](../fase-2/persiapan.md) · Mulai dari siklus pengawasan dan pemisahan jabatan dari hak.

2026-12-31 · Pemeriksaan lokal lulus. Pilot dan produksi ditahan.
