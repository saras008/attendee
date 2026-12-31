# 13 · Pastikan jalur perangkat pilot

Status: ready-for-agent

Prioritas: P0 · Fase 1 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q71, Q178, Q181

Prasyarat: [06](06-auth.md)

## Tujuan dan kondisi

Tersedia alur keamanan web. Aktivasi perangkat produksi memiliki pembatasan tersendiri.

**Tujuan** — Buktikan onboarding, penggantian dan pemulihan perangkat yang diizinkan tanpa mematikan pembatas produksi.

## Lingkup dan batas

Ikuti ADR 0024 dan batas perangkat. Pertahankan faktor kedua yang sudah terdaftar. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Perangkat dicabut tidak dapat mengirim ulang sesi dan petugas baru dapat menggunakan jalur pilot yang disahkan.
- [x] Uji sesi kedaluwarsa dan akun dengan peran benar tetapi lingkup salah.
- [x] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Tahan aktivasi dan pertahankan pemeriksaan identitas yang telah berlaku.

## Titik pemeriksaan dan acuan uji

[app/services/web_security.py](<../../../app/services/web_security.py>) · [tests/test_web_security.py](<../../../tests/test_web_security.py>) · [app/services/device_replacements.py](<../../../app/services/device_replacements.py>) · [tests/test_device_replacements.py](<../../../tests/test_device_replacements.py>)

## Bukti penyelesaian

[Bukti lokal dan syarat aktivasi](../fase-1/perangkat-pilot.md)

## Comments

2026-12-31 · Pendaftaran pada lokasi nonaktif semula diterima. Perbaikan lulus simulasi organisasi dan lokasi nonaktif, pencabutan, pemulihan serta uji Flutter. Pilot fisik dan produksi belum disahkan.
