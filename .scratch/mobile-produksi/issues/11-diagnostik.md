# Periksa privasi dan integrasikan Crashlytics

Status: needs-triage

P0 · Fase 6 · Penanggung jawab usulan — Privasi + Android

Prasyarat langsung — [25](25-lingkungan.md), [29](29-privasi.md)

## Tujuan dan kondisi awal

Ikuti butir 30 dalam [spesifikasi](../spec.md).

Keputusan penyedia sudah ada, aktivasi belum terbukti. Periksa kembali pada revisi yang dikerjakan.

Rujukan — [mobile/lib/main.dart](../../../mobile/lib/main.dart), [docs/adr/0037-diagnostik-mobile.md](../../../docs/adr/0037-diagnostik-mobile.md)

## Ruang lingkup dan kontrak

Terapkan Crashlytics di staging setelah peninjauan privasi. Periksa data otomatis dan simbol build. Tidak termasuk penyempurnaan visual P2 atau distribusi massal.

Tidak mengusulkan endpoint baru dalam tiket ini.

## Aturan dari [spesifikasi](../spec.md)

- Q30 — Gunakan Firebase Crashlytics setelah pemeriksaan privasi sesuai ADR 0037.

## Uji dan kriteria penerimaan

- [ ] Picu crash sintetis di staging. Telusuri versi dan modul, periksa muatan serta angka sesi. Tolak bila ada data terlarang.
- [ ] Lampirkan hasil yang dapat diulang sesuai [matriks](../test-matrix.md) dan [kriteria bersama](../acceptance-criteria.md).

## Risiko dan pemulihan

Matikan pengiriman jika redaksi gagal. Jangan sertakan token, identitas, lokasi atau foto.

Ikuti [prosedur perubahan](../implementation-plan.md) bila skema atau kontrak berubah.

## Bukti penyelesaian

Belum diverifikasi. Catat revisi, lingkungan, hasil aktual dibanding target, tautan artefak tersanitasi, risiko tersisa dan pemeriksa di [progres](../progress.md).

## Comments

Kontrak sebelum implementasi · Aplikasi belum memuat SDK Firebase. Tanpa endpoint, migrasi, perubahan token atau akses lintas organisasi. Batasi integrasi Dart pada callback recordError staging setelah peninjauan, nonaktifkan pengumpulan otomatis dan uji dengan penampung lokal tanpa layanan eksternal. Pengiriman nyata, data otomatis dan simbol belum disetujui.

[Verifikasi lokal](../verification-11.md) · 11 tes lulus, termasuk enam tes diagnostik. Pengiriman tetap nonaktif. SDK, data otomatis, simbol dan hitungan sesi staging belum diverifikasi.
