# 07 · Satukan pusat keamanan

Status: ready-for-agent

Prioritas: P1 · Fase 1 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q180, Q194

Prasyarat: [06](06-auth.md)

## Tujuan dan kondisi

Tersedia alur keamanan web. Aktivasi perangkat produksi memiliki pembatasan tersendiri.

**Tujuan** — Hubungkan sesi, perangkat, peringatan, pemeriksaan hak dan pemulihan dengan audit terbatas.

## Lingkup dan batas

Ikuti ADR 0024 dan batas perangkat. Pertahankan faktor kedua yang sudah terdaftar. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Admin organisasi hanya melihat kejadian dalam lingkupnya dan dapat melacak tindakan terkait.
- [x] Uji sesi kedaluwarsa dan akun dengan peran benar tetapi lingkup salah.
- [x] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Tahan aktivasi dan pertahankan pemeriksaan identitas yang telah berlaku.

## Titik pemeriksaan dan acuan uji

[app/services/web_security.py](<../../../app/services/web_security.py>) · [tests/test_web_security.py](<../../../tests/test_web_security.py>)

## Bukti penyelesaian

[Bukti lokal dan risiko tersisa](../fase-1/pusat-keamanan.md)

## Comments

2026-12-31 · Panel keamanan pribadi dan tinjauan organisasi lulus lokal. UAT dan verifikasi perangkat nyata masih terbuka.
