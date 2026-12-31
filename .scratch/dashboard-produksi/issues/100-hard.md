# 100 · Periksa konfigurasi rilis

Status: ready-for-agent

Prioritas: P0 · Fase 1 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q176

Prasyarat: [88](88-env.md), [06](06-auth.md)

## Tujuan dan kondisi

Readiness memeriksa database dan Redis. Panduan deployment memakai satu server.

**Tujuan** — Verifikasi HTTPS, header, pembatasan laju, unggahan, penyimpanan privat dan pemindaian dependensi.

## Lingkup dan batas

Ikuti docs/PRODUCTION_DEPLOYMENT.md. Lindungi jalur absensi dan SOS. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Konfigurasi placeholder tidak lolos dan objek privat memerlukan akses berwenang.
- [ ] Uji kegagalan dependensi di staging dan buktikan peringatan serta pemulihan.
- [ ] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Hentikan rilis dan kembali ke versi teruji dengan migrasi kompatibel.

## Titik pemeriksaan dan acuan uji

[app/main.py](<../../../app/main.py>) · [tests/test_health.py](<../../../tests/test_health.py>)

## Bukti penyelesaian

[Bukti lokal dan pemeriksaan terbuka](../fase-1/penutupan.md)

## Comments

2026-12-31 · [Evaluasi dan urutan kerja](../fase-1/penutupan.md) · 45 regresi lokal lulus. TLS, pemindaian dan gangguan staging belum terverifikasi.

31 Desember 2026 UTC · Verifikasi lokal sebagian. [Hasil dan batas uji](../readiness/100-102-103.md). Aktivasi ditahan.

31 Desember 2026 UTC · [Gelombang 3](../readiness/w3-100.md). Temuan pemindaian terbuka. Rilis ditahan.

1 Januari 2027 WIB · [Pengamanan API dan PostgreSQL Gelombang 4](../readiness/w4-compose.md). Status rilis tetap ditahan.
