# 17 · Simpan preferensi dashboard

Status: ready-for-agent

Prioritas: P2 · Fase 2 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q212

Prasyarat: [16](16-table.md)

## Tujuan dan kondisi

Navigasi memfilter hak dan preview. Tersedia komponen DataTable bersama.

**Tujuan** — Kelola favorit, lokasi awal, widget, kepadatan dan notifikasi per akun.

## Lingkup dan batas

Jaga URL lama dan jangan simpan data pribadi dalam filter URL. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Pencabutan lokasi menghapus pilihan yang tidak sah dan alarm kritis tetap tampak.
- [x] Ulangi dengan peran terbatas, keyboard dan layar sempit.
- [x] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Pulihkan komponen lama dan pertahankan tautan pengguna.

## Titik pemeriksaan dan acuan uji

[frontend/src/lib/auth/permissions.ts](<../../../frontend/src/lib/auth/permissions.ts>) · [frontend/src/lib/auth/permissions.test.ts](<../../../frontend/src/lib/auth/permissions.test.ts>)

## Bukti penyelesaian

[Bukti lokal, batas dan pemulihan](../fase-2/ruang-kerja.md)

## Comments

2026-12-31 · Preferensi per akun, pencabutan lokasi serta alarm kritis diuji. Rilis ditahan.
