# 16 · Seragamkan tabel dan kondisi halaman

Status: ready-for-agent

Prioritas: P1 · Fase 2 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q210-211

Prasyarat: [15](15-nav.md)

## Tujuan dan kondisi

Navigasi memfilter hak dan preview. Tersedia komponen DataTable bersama.

**Tujuan** — Terapkan komponen bersama untuk filter, sortir, halaman server, simpan kolom dan kondisi Q211.

## Lingkup dan batas

Jaga URL lama dan jangan simpan data pribadi dalam filter URL. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Filter kosong berbeda dari galat dan konflik simpan tidak menimpa perubahan pengguna lain.
- [x] Ulangi dengan peran terbatas, keyboard dan layar sempit.
- [x] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Pulihkan komponen lama dan pertahankan tautan pengguna.

## Titik pemeriksaan dan acuan uji

[frontend/src/lib/auth/permissions.ts](<../../../frontend/src/lib/auth/permissions.ts>) · [frontend/src/lib/auth/permissions.test.ts](<../../../frontend/src/lib/auth/permissions.test.ts>) · [frontend/src/components/shared/data-table.tsx](<../../../frontend/src/components/shared/data-table.tsx>)

## Bukti penyelesaian

[Bukti lokal, batas dan pemulihan](../fase-2/ruang-kerja.md)

## Comments

2026-12-31 · [Audit 01](../audit-01/hasil.md) · Lokasi menampilkan kosong bersama galat 503.

2026-12-31 · Kontrol bersama, lokasi dan audit teruji. Perlindungan konflik berlaku untuk penyimpanan berversi. Rilis ditahan.
