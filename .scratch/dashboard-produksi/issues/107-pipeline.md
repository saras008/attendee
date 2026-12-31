# 107 · Otomatiskan pemeriksaan rilis

Status: ready-for-agent

Prioritas: P0 · Fase 10 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q195-197

Prasyarat: [88](88-env.md)

## Tujuan dan kondisi

Readiness memeriksa database dan Redis. Panduan deployment memakai satu server.

**Tujuan** — Tambahkan staging, pengujian jalur kritis, persetujuan dan uji fungsi inti ke proses CI.

## Lingkup dan batas

Ikuti docs/PRODUCTION_DEPLOYMENT.md. Lindungi jalur absensi dan SOS. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Kegagalan migrasi atau uji isolasi menghentikan rilis sebelum langkah produksi.
- [ ] Uji kegagalan dependensi di staging dan buktikan peringatan serta pemulihan.
- [ ] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Hentikan rilis dan kembali ke versi teruji dengan migrasi kompatibel.

## Titik pemeriksaan dan acuan uji

[app/main.py](<../../../app/main.py>) · [tests/test_health.py](<../../../tests/test_health.py>) · [.github/workflows/ci.yml](<../../../.github/workflows/ci.yml>)

## Bukti penyelesaian

[Bukti lokal](../readiness/107-108.md)

## Comments

2026-12-31 · [Audit 01](../audit-01/pengujian.md) · Periksa dua selisih visual logo dan kegagalan fixture ekspor sebelum meloloskan pipeline.

2026-12-31 · [Uji ulang 01](../audit-01/verifikasi.md) · Vitest 204/204. Playwright 21/23. Dua snapshot desktop masih berbeda di area logo.

31 Desember 2026 UTC · Verifikasi lokal sebagian. [Hasil dan batas uji](../readiness/107-108.md). Aktivasi ditahan.

31 Desember 2026 UTC · [Gelombang 3](../readiness/w3-101-107-108.md). Menunggu CI hosted. Rilis ditahan.

1 Januari 2027 WIB · [Pengamanan API dan PostgreSQL Gelombang 4](../readiness/w4-compose.md). Status rilis tetap ditahan.
