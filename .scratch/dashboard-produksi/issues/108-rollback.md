# 108 · Latih rollback versi

Status: ready-for-human

Prioritas: P0 · Fase 10 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q196, Q199

Prasyarat: [107](107-pipeline.md), [103](103-restore.md)

## Tujuan dan kondisi

Readiness memeriksa database dan Redis. Panduan deployment memakai satu server.

**Tujuan** — Verifikasi migrasi, kompatibilitas mobile, aktivasi bertahap dan pemulihan skema sulit dibalik pada salinan.

## Lingkup dan batas

Ikuti docs/PRODUCTION_DEPLOYMENT.md. Lindungi jalur absensi dan SOS. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [ ] Versi mobile yang didukung masih berfungsi setelah pembatalan rilis dan data lama utuh.
- [ ] Uji kegagalan dependensi di staging dan buktikan peringatan serta pemulihan.
- [ ] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Hentikan rilis dan kembali ke versi teruji dengan migrasi kompatibel.

## Titik pemeriksaan dan acuan uji

[app/main.py](<../../../app/main.py>) · [tests/test_health.py](<../../../tests/test_health.py>)

## Bukti penyelesaian

[Bukti lokal](../readiness/107-108.md)

## Comments

31 Desember 2026 UTC · Verifikasi lokal sebagian. [Hasil dan batas uji](../readiness/107-108.md). Aktivasi ditahan.

31 Desember 2026 UTC · [Gelombang 3](../readiness/w3-101-107-108.md). Menunggu verifikasi perangkat. Rilis ditahan.

1 Januari 2027 WIB · [Pengamanan API dan PostgreSQL Gelombang 4](../readiness/w4-compose.md). Status rilis tetap ditahan.
