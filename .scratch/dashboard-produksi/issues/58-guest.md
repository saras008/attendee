# 58 · Kelola kunjungan lokasi

Status: ready-for-agent

Prioritas: P2 · Fase 6 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q87

Prasyarat: [55](55-post.md), [10](10-privacy.md)

## Tujuan dan kondisi

BKO pengganti mewarisi penugasan. Alur lama membatasi penggantian setelah check-in.

**Tujuan** — Batasi data tamu, kendaraan, kartu, penerimaan dan waktu keluar per lokasi.

## Lingkup dan batas

Kebutuhan pengganti tetap satu. Terapkan ADR 0031 untuk interval dan ADR 0015 untuk menit kerja. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Daftar darurat hanya berisi tamu aktif dan data kedaluwarsa ditangani sesuai retensi.
- [x] Uji penugasan bertabrakan dan serah terima tanpa penerima.
- [x] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Hentikan perubahan tugas dan rekonsiliasi interval tanpa menimpa jejak kehadiran.

## Titik pemeriksaan dan acuan uji

[app/roster/service.py](<../../../app/roster/service.py>) · [tests/test_roster_api.py](<../../../tests/test_roster_api.py>)

## Bukti penyelesaian

[Bukti sintetis, batas dan pemulihan](../fase-6/security-55-60.md)

## Comments

[Verifikasi Fase 7](../fase-7/verifikasi-74.md) · Lulus lokal, persetujuan retensi 10 tertunda.
