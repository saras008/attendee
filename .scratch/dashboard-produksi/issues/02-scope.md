# 02 · Uji batas akses gabungan

Status: ready-for-agent

Prioritas: P0 · Fase 1 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q2, Q66-67, Q176

Prasyarat: [01](01-audit.md)

## Tujuan dan kondisi

Backend mengelola beberapa pemberian peran. RLS belum menjadi batas aktif yang terverifikasi.

**Tujuan** — Susun matriks baca, ubah, ekspor dan akses sensitif di backend untuk setiap profil.

## Lingkup dan batas

Pertahankan pemeriksaan server pada setiap organisasi, lokasi dan tindakan. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Kasus akses wajib

| Konteks | Hasil |
|---|---|
| Supervisor A, auditor B | Hak supervisi A tidak diwariskan ke B |
| Dua klien di satu lokasi | Agregat, rincian dan ekspor hanya memuat kontrak sendiri |
| Pencabutan saat sesi aktif | Permintaan berikutnya ditolak tanpa data dari cache |
| Akun Employee tanpa peran web | Tidak memperoleh dashboard melalui tautan langsung |

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Supervisor A dan auditor B tidak bisa menulis di B atau membaca organisasi C melalui URL langsung.
- [x] Uji lintas organisasi, dua peran berbeda dan pencabutan akses saat sesi aktif.
- [x] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Hentikan pemberian baru, pulihkan kebijakan terakhir yang sah dan periksa audit.

## Titik pemeriksaan dan acuan uji

[app/phase6/services.py](<../../../app/phase6/services.py>) · [tests/test_phase6_api.py](<../../../tests/test_phase6_api.py>)

## Bukti penyelesaian

[Hasil dan batas verifikasi](../fase-1/verifikasi.md) · [Bukti tiket](../fase-1/akses.md)

## Comments

2026-12-31 · Matriks sepuluh profil dan regresi isolasi lulus. Akses ambigu ditolak. Rilis tetap ditahan.
