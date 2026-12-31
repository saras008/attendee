# 34 · Pulihkan sinkronisasi absensi

Status: ready-for-agent

Prioritas: P0 · Fase 3 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q30, Q191

Prasyarat: [13](13-device.md), [28](28-attendance.md)

## Tujuan dan kondisi

Sinkronisasi dan izin memiliki alur terpisah dari Ringkasan.

**Tujuan** — Tampilkan antrean diketahui server dan pulihkan bukti tertunda tanpa duplikasi.

## Lingkup dan batas

Jangan tetapkan alpa saat tinjauan masih berjalan. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Pengiriman ulang setelah koneksi putus menghasilkan satu catatan, lewat 24 jam masuk jalur manual.
- [x] Uji dua zona lokasi, pergantian hari dan pengulangan permintaan.
- [x] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Jeda pengulangan otomatis dan rekonsiliasi pengajuan tertunda.

## Titik pemeriksaan dan acuan uji

[app/sync/api.py](<../../../app/sync/api.py>) · [tests/test_attendance_continuity.py](<../../../tests/test_attendance_continuity.py>) · [mobile/lib/features](<../../../mobile/lib/features>)

## Bukti penyelesaian

[Bukti lokal dan pemulihan](../fase-3/gelombang-28-36.md)

## Comments

2026-12-31 · [Persiapan Fase 3](../fase-3/persiapan.md) · Uji awal mencakup pengiriman ulang dan kebijakan luring. Antrean web dan batas 24 jam perlu bukti terpisah setelah 28.

2026-12-31 · [Verifikasi gabungan](../fase-3/gelombang-28-36.md) lulus lokal. Pilot dan produksi ditahan.
