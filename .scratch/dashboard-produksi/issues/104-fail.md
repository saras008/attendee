# 104 · Latih gangguan dan pemeliharaan

Status: ready-for-human

Prioritas: P0 · Fase 10 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q191, Q199

Prasyarat: [34](34-sync.md), [89](89-worker.md), [101](101-metrics.md)

## Tujuan dan kondisi

Readiness memeriksa database dan Redis. Panduan deployment memakai satu server.

**Tujuan** — Simulasikan kegagalan dependensi, mode hanya baca, pemberitahuan dan prosedur alternatif.

## Lingkup dan batas

Ikuti docs/PRODUCTION_DEPLOYMENT.md. Lindungi jalur absensi dan SOS. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [ ] Setelah layanan pulih antrean tidak menggandakan transaksi dan operator mengetahui kanal darurat pengganti.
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
