# 15 · Satukan desain dan navigasi

Status: ready-for-agent

Prioritas: P1 · Fase 2 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q208-209

Prasyarat: [02](02-scope.md)

## Tujuan dan kondisi

Navigasi memfilter hak dan preview. Tersedia komponen DataTable bersama.

**Tujuan** — Kelompokkan menu sesuai Q209, pertahankan URL lama dan uji fokus keyboard serta pembaca layar.

## Lingkup dan batas

Jaga URL lama dan jangan simpan data pribadi dalam filter URL. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Pengguna tanpa akses tidak melihat menu dan pengalihan lama mempertahankan konteks yang sah.
- [x] Ulangi dengan peran terbatas, keyboard dan layar sempit.
- [x] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Pulihkan komponen lama dan pertahankan tautan pengguna.

## Titik pemeriksaan dan acuan uji

[frontend/src/lib/auth/permissions.ts](<../../../frontend/src/lib/auth/permissions.ts>) · [frontend/src/lib/auth/permissions.test.ts](<../../../frontend/src/lib/auth/permissions.test.ts>)

## Bukti penyelesaian

[Bukti lokal, batas dan pemulihan](../fase-2/ruang-kerja.md)

## Comments

2026-12-31 · [Evaluasi dan urutan kerja](../fase-2/persiapan.md) · Uji menu dan URL lama sebelum menyeragamkan tabel.

2026-12-31 · Menu sesuai izin, keyboard dan empat pengalihan diuji. Uji pembaca layar manual masih terbuka. Rilis ditahan.
