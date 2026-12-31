# 88 · Isolasi lingkungan dan konfigurasi

Status: ready-for-agent

Prioritas: P0 · Fase 1 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q6, Q172-173

Prasyarat: [01](01-audit.md)

## Tujuan dan kondisi

Readiness memeriksa database dan Redis. Panduan deployment memakai satu server.

**Tujuan** — Pisahkan domain, penyimpanan, kredensial, database dan jalur BFF pada lingkungan uji.

## Lingkup dan batas

Ikuti docs/PRODUCTION_DEPLOYMENT.md. Lindungi jalur absensi dan SOS. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Sebelum menjalankan fixture

Verifikasi identitas lingkungan dan sifat sekali pakai database dengan operator tanpa mencetak kredensial. Gunakan unit test konfigurasi dengan nilai sintetis untuk memastikan target ambigu ditolak. Bila verifikasi gagal, hentikan pengujian database. Jangan pernah menjalankan fixture untuk membuktikan bahwa database nyata terlindungi.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Pemeriksaan awal menolak target dev atau produksi untuk fixture destruktif dan rahasia tidak masuk log.
- [x] Uji kegagalan dependensi di staging dan buktikan peringatan serta pemulihan.
- [x] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Hentikan rilis dan kembali ke versi teruji dengan migrasi kompatibel.

## Titik pemeriksaan dan acuan uji

[app/main.py](<../../../app/main.py>) · [tests/test_health.py](<../../../tests/test_health.py>)

## Bukti penyelesaian

[Hasil dan batas verifikasi](../fase-1/verifikasi.md) · [Bukti tiket](../fase-1/lingkungan.md)

## Comments

2026-12-31 · Guard fixture, render staging serta latihan pemulihan lokal lulus. Verifikasi deployment lengkap tetap terbuka. Rilis tetap ditahan.

1 Januari 2027 WIB · [Pengamanan API dan PostgreSQL Gelombang 4](../readiness/w4-compose.md). Status rilis tetap ditahan.
