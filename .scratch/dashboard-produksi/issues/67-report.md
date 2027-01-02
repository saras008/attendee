# 67 · Selaraskan sumber rekap dan filter

Status: ready-for-agent

Prioritas: P0 · Fase 8 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q141-142, Q146-147

Prasyarat: [28](28-attendance.md), [43](43-bko.md), [02](02-scope.md)

## Tujuan dan kondisi

Tersedia laporan, ekspor dan edisi dengan penguncian. Jalur berfoto memiliki aturan tersendiri.

**Tujuan** — Gunakan konteks historis, pisahkan hari, durasi dan penugasan, periksa ulang filter tersimpan.

## Lingkup dan batas

Ikuti ADR 0005 dan 0026. Bedakan izin baca dan unduh. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [x] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [x] Mutasi setelah periode tidak memindahkan rekap dan dua shift satu hari tidak menggandakan personel.
- [x] Uji data lintas periode dan pencabutan hak setelah pekerjaan dimulai.
- [ ] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Tahan publikasi dan pertahankan versi resmi serta audit sebelumnya.

## Titik pemeriksaan dan acuan uji

[app/phase6/reports.py](<../../../app/phase6/reports.py>) · [tests/test_reports_api.py](<../../../tests/test_reports_api.py>)

## Bukti penyelesaian

[Bukti lokal, batas dan pemulihan](../fase-7/historis-67.md)

## Comments

2026-12-31 · [Audit 01](../audit-01/pengujian.md) · Lengkapi fixture opsi ekspor foto di reports.spec.ts dan ulangi Rekap pada dua ukuran.

2026-12-31 · [Uji ulang 01](../audit-01/verifikasi.md) · Fixture foto diperbaiki. Rekap kembali lulus di dua ukuran layar.

[Regresi parsial pendukung 68](../fase-7/periode-68.md) · Rekap historis HR, filter lintas organisasi, dua penugasan dan kontrol ekspor telah diuji. Verifikasi lanjutan penyebut kewajiban tercatat pada bukti tiket 67.
