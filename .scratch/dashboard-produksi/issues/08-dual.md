# 08 · Pisahkan pengaju dan penyetuju

Status: ready-for-agent

Prioritas: P0 · Fase 1 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q179

Prasyarat: [06](06-auth.md)

## Tujuan dan kondisi

Backend mengelola beberapa pemberian peran. RLS belum menjadi batas aktif yang terverifikasi.

**Tujuan** — Terapkan pemeriksaan identitas, versi dan persetujuan independen pada tindakan kritis Q179.

## Lingkup dan batas

Pertahankan pemeriksaan server pada setiap organisasi, lokasi dan tindakan. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Dua peran pada akun yang sama tetap gagal menyetujui permintaan sendiri dan perubahan membatalkan persetujuan.
- [x] Uji lintas organisasi, dua peran berbeda dan pencabutan akses saat sesi aktif.
- [x] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Hentikan pemberian baru, pulihkan kebijakan terakhir yang sah dan periksa audit.

## Titik pemeriksaan dan acuan uji

[app/phase6/services.py](<../../../app/phase6/services.py>) · [tests/test_phase6_api.py](<../../../tests/test_phase6_api.py>)

## Bukti penyelesaian

[Bukti lokal dan risiko tersisa](../fase-1/persetujuan.md)

## Comments

2026-12-31 · Uji identitas, versi, pencabutan, penolakan dan penggunaan sekali lulus. UAT setiap operasi kritis masih terbuka.
