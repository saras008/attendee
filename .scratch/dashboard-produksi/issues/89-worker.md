# 89 · Isolasi antrean prioritas

Status: ready-for-agent

Prioritas: P0 · Fase 10 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q175, Q191

Prasyarat: [88](88-env.md)

## Tujuan dan kondisi

Readiness memeriksa database dan Redis. Panduan deployment memakai satu server.

**Tujuan** — Pisahkan notifikasi darurat dari ekspor, impor, pencadangan dan perhitungan massal.

## Lingkup dan batas

Ikuti docs/PRODUCTION_DEPLOYMENT.md. Lindungi jalur absensi dan SOS. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Ekspor besar bersamaan tidak menghambat penerimaan SOS dan pekerjaan terputus aman diulang.
- [ ] Uji kegagalan dependensi di staging dan buktikan peringatan serta pemulihan.
- [ ] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Hentikan rilis dan kembali ke versi teruji dengan migrasi kompatibel.

## Titik pemeriksaan dan acuan uji

[app/main.py](<../../../app/main.py>) · [tests/test_health.py](<../../../tests/test_health.py>)

## Bukti penyelesaian

[Bukti lokal](../readiness/89-104.md)

## Comments

31 Desember 2026 UTC · Verifikasi lokal sebagian. [Hasil dan batas uji](../readiness/89-104.md). Aktivasi ditahan.
