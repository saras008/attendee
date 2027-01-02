# 57 · Serahkan pos dan buku mutasi

Status: ready-for-agent

Prioritas: P1 · Fase 6 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q85-86

Prasyarat: [44](44-handover.md), [55](55-post.md)

## Tujuan dan kondisi

BKO pengganti mewarisi penugasan. Alur lama membatasi penggantian setelah check-in.

**Tujuan** — Catat inventaris, kunci, temuan, koreksi, penerimaan dan pengecualian pergantian.

## Lingkup dan batas

Kebutuhan pengganti tetap satu. Terapkan ADR 0031 untuk interval dan ADR 0015 untuk menit kerja. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Pengganti datang sebelum akhir shift dapat menerima, pengganti terlambat memicu eskalasi.
- [x] Uji penugasan bertabrakan dan serah terima tanpa penerima.
- [x] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Hentikan perubahan tugas dan rekonsiliasi interval tanpa menimpa jejak kehadiran.

## Titik pemeriksaan dan acuan uji

[app/roster/service.py](<../../../app/roster/service.py>) · [tests/test_roster_api.py](<../../../tests/test_roster_api.py>)

## Bukti penyelesaian

[Bukti sintetis, batas dan pemulihan](../fase-6/security-55-60.md)

## Comments
