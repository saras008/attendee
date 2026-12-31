# 102 · Buktikan pencadangan menyeluruh

Status: ready-for-human

Prioritas: P0 · Fase 10 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q188

Prasyarat: [88](88-env.md), [10](10-privacy.md)

## Tujuan dan kondisi

Backup database tidak dengan sendirinya menyertakan objek bukti eksternal.

**Tujuan** — Verifikasi database, WAL, konfigurasi, objek dan salinan terpisah dengan kontrol akses.

## Lingkup dan batas

Ikuti ADR 0027 dan 0028. Pertahankan audit terpisah. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Pemulihan sampel mencocokkan metadata dan objek dan kegagalan siklus memicu pemberitahuan.
- [x] Uji arsip tidak lengkap dan kegagalan validasi di database pemulihan terpisah.
- [ ] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Batalkan peralihan dan pertahankan database aktif.

## Titik pemeriksaan dan acuan uji

[app/backups/database_worker.py](<../../../app/backups/database_worker.py>) · [tests/test_database_backups.py](<../../../tests/test_database_backups.py>) · [.scratch/database-backup/spec.md](<../../../.scratch/database-backup/spec.md>) · [.scratch/backup-foto-r2/spec.md](<../../../.scratch/backup-foto-r2/spec.md>)

## Bukti penyelesaian

[Bukti lokal](../readiness/100-102-103.md)

## Comments

31 Desember 2026 UTC · Verifikasi lokal sebagian. [Hasil dan batas uji](../readiness/100-102-103.md). Aktivasi ditahan.

31 Desember 2026 UTC · [Gelombang 3](../readiness/w3-102-103.md). Menunggu bukti luar host. Rilis ditahan.

1 Januari 2027 WIB · [Pengamanan API dan PostgreSQL Gelombang 4](../readiness/w4-compose.md). Status rilis tetap ditahan.
