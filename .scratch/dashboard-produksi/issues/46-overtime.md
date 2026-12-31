# 46 · Pisahkan realisasi dan keputusan lembur

Status: ready-for-agent

Prioritas: P0 · Fase 4 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q49, Q155

Prasyarat: [28](28-attendance.md), [43](43-bko.md)

## Tujuan dan kondisi

BKO pengganti mewarisi penugasan. Alur lama membatasi penggantian setelah check-in.

**Tujuan** — Hitung menit lintas penugasan satu kali dan tampilkan selisih aktual, layak dan disetujui.

## Lingkup dan batas

Kebutuhan pengganti tetap satu. Terapkan ADR 0031 untuk interval dan ADR 0015 untuk menit kerja. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Tambahan 45 menit dengan ambang 30 mempertahankan 45 menit dan hanya persetujuan masuk payroll.
- [x] Uji penugasan bertabrakan dan serah terima tanpa penerima.
- [x] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Hentikan perubahan tugas dan rekonsiliasi interval tanpa menimpa jejak kehadiran.

## Titik pemeriksaan dan acuan uji

[app/roster/service.py](<../../../app/roster/service.py>) · [tests/test_roster_api.py](<../../../tests/test_roster_api.py>)

## Bukti penyelesaian

[Bukti lokal dan pemulihan](../fase-4/operasional-42-46.md)

## Comments

2026-12-31 · [Verifikasi akhir Fase 4](../fase-4/operasional-42-46.md) lulus lokal. Pilot dan produksi ditahan.
