# 74 · Verifikasi kelulusan Driver outsourcing

Status: ready-for-human

Prioritas: P0 · Fase 6 · Driver outsourcing

Sumber: [Spesifikasi](../spec.md) Q97-101, Q207

Prasyarat: [66](66-duty.md), [68](68-period.md), [73](73-portal.md)

## Tujuan dan kondisi

Panduan Driver membatasi uji pada data sintetis sampai seluruh P0 lulus.

**Tujuan** — Lengkapi bukti tiga kelompok P0 pada organisasi sintetis sesuai panduan rollout.

## Lingkup dan batas

Ikuti ADR 0023 dan docs/driver-rollout.md. Satu klien aktif, tanpa pool cadangan. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Organisasi kontrol tidak berubah dan pengalihan ditahan jika ada transaksi lama atau pemeriksaan gagal.
- [x] Uji organisasi kontrol dan transaksi lama yang belum selesai.
- [ ] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Hentikan perluasan. Jangan mengandalkan sakelar balik. Ikuti pemulihan yang teruji.

## Titik pemeriksaan dan acuan uji

[app/driver/outsourcing.py](<../../../app/driver/outsourcing.py>) · [tests/test_driver_outsourcing.py](<../../../tests/test_driver_outsourcing.py>) · [docs/driver-rollout.md](<../../../docs/driver-rollout.md>)

## Bukti penyelesaian

[Bukti sintetis, batas dan pemulihan](../fase-6/driver-pengaduan.md)

## Comments

2026-12-31 · [Audit 01](../audit-01/pengujian.md) · Periksa simulasi step-up pada ekspor PDF dan ulangi dengan klien terpetakan.

2026-12-31 · [Uji ulang 01](../audit-01/verifikasi.md) · Verifikasi ekspor berhasil dan ditolak sudah diuji. Klien khusus Driver masih menerima 403 di overview laporan umum. Periksa navigasi ke portal Driver.

[Verifikasi Fase 7](../fase-7/verifikasi-74.md) · Regresi P0 parsial, menunggu 66 dan penerimaan lintas modul.

[Evaluasi terbaru](../fase-7/evaluasi-6-7.md) · P0 lokal parsial, menunggu 66 dan penerimaan lapangan.
