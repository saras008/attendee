# 47 · Tunjukkan kesegaran tiap bagian

Status: ready-for-agent

Prioritas: P0 · Fase 5 · Lingkup modul terkait

Sumber: [Spesifikasi](../spec.md) Q7-8, Q10-11, Q17

Prasyarat: [28](28-attendance.md), [02](02-scope.md)

## Tujuan dan kondisi

Ringkasan memuat data langsung, antrean dan tren dalam siklus terpisah.

**Tujuan** — Pisahkan waktu sukses tiap permintaan Ringkasan dan pertahankan filter saat membuka rincian.

## Lingkup dan batas

Gunakan definisi pemenuhan ADR 0002 dan pembaruan terpisah ADR 0029. Batasi perubahan pada alur ini dan dependensi langsungnya. Penerapan ke produksi, pengiriman eksternal serta perubahan kebijakan yang belum disetujui berada di luar tiket.

**Akses** — Periksa identitas, tindakan dan lingkup organisasi, lokasi atau kontrak pada server untuk setiap operasi terkait. Batasi artefak pengujian kepada petugas berwenang.

## Verifikasi

- [ ] Reproduksi kondisi awal menggunakan contoh sintetis. Jika sudah terpenuhi, lampirkan regresi tanpa mengulang implementasi.
- [ ] Dua kegagalan kehadiran tetap diperingatkan walau tren berhasil dan lokasi berubah tidak mewarisi data lama.
- [ ] Uji satu sumber gagal dan pergantian filter saat permintaan belum selesai.
- [ ] Penuhi [definisi selesai](../acceptance-criteria.md) dan perbarui [pelacak](../implementation-progress.md).

## Risiko dan pemulihan

Jika hasil menyimpang dari syarat di atas, tahan aktivasi. Nonaktifkan tampilan baru dan pertahankan peringatan aktif.

## Titik pemeriksaan dan acuan uji

[app/phase6/dashboard_summary.py](<../../../app/phase6/dashboard_summary.py>) · [tests/test_dashboard_summary_round1.py](<../../../tests/test_dashboard_summary_round1.py>) · [frontend/src/app/(portal)/dashboard/page.tsx](<../../../frontend/src/app/(portal)/dashboard/page.tsx>) · [.scratch/audit-alur-814/issues/08-filter-cuti.md](<../../../.scratch/audit-alur-814/issues/08-filter-cuti.md>)

## Bukti penyelesaian

Belum dilampirkan. Isi versi, lingkungan, langkah dan hasil aktual, tautan bukti tersamarkan, risiko tersisa dan peninjau.

## Comments
