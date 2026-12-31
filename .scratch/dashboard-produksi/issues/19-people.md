# 19 · Jaga identitas dan status karyawan

Status: ready-for-agent

Prioritas: P0 · Fase 2 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q55-58, Q74

Prasyarat: [02](02-scope.md)

## Tujuan dan kondisi

Profil, status dan lokasi dikelola terpisah dari akun dan sesi.

**Tujuan** — Pisahkan status hubungan kerja, akun dan kesiapan serta periksa duplikasi dan tab profil.

## Lingkup dan batas

Ikuti ADR 0032. Jabatan dan penempatan tidak otomatis memberi kewenangan. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Nama serupa memicu tinjauan tanpa penggabungan dan Super Admin tidak melihat kontak pribadi.
- [x] Uji perubahan efektif lintas bulan dan kegagalan sebagian saat menyimpan.
- [x] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Bekukan perubahan baru dan rekonsiliasi riwayat tanpa mengaktifkan akses lama.

## Titik pemeriksaan dan acuan uji

[app/services/employee_service.py](<../../../app/services/employee_service.py>) · [tests/test_employees.py](<../../../tests/test_employees.py>)

## Bukti penyelesaian

[Hasil, batas dan pemulihan](../fase-2/identitas.md)

## Comments

2026-12-31 · [Evaluasi dan urutan kerja](../fase-2/persiapan.md) · Prioritas pertama. Tujuh regresi awal lulus, cakupan baru masih terbuka.

2026-12-31 · Riwayat periode, tinjauan kemiripan nama, penyamaran kontak dan pemisahan status lulus lokal. Pemeriksaan kesiapan penuh tetap pada 26.
