# 20 · Samakan validasi akun

Status: ready-for-agent

Prioritas: P0 · Fase 2 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q58, Q67, Q71

Prasyarat: [19](19-people.md), [06](06-auth.md)

## Tujuan dan kondisi

Seleksi massal menyaring status karyawan. Jalur tunggal perlu dibuktikan setara.

**Tujuan** — Samakan pemeriksaan akun tunggal dan massal untuk status, tautan identitas dan lokasi aktif.

## Lingkup dan batas

Ikuti ADR 0024 dan batas perangkat. Pertahankan faktor kedua yang sudah terdaftar. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Personel berhenti dan lokasi nonaktif ditolak konsisten, pengulangan batch tidak membuat akun ganda.
- [x] Uji sesi kedaluwarsa dan akun dengan peran benar tetapi lingkup salah.
- [x] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Tahan aktivasi dan pertahankan pemeriksaan identitas yang telah berlaku.

## Titik pemeriksaan dan acuan uji

[app/services/employee_account_service.py](<../../../app/services/employee_account_service.py>) · [tests/test_accounts.py](<../../../tests/test_accounts.py>)

## Bukti penyelesaian

[Bukti lokal dan pemulihan](../fase-2/akun.md)

## Comments

2026-12-31 · Verifikasi lokal lulus. Pilot dan produksi ditahan.
