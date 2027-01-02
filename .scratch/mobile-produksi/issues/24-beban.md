# Ukur kapasitas dan isolasi pekerjaan berat

Status: needs-triage

P0 · Fase 7 · Penanggung jawab usulan — Infrastruktur + QA

Prasyarat langsung — [31](31-inti.md), [32](32-indikator.md)

## Tujuan dan kondisi awal

Ikuti butir 61–62 dalam [spesifikasi](../spec.md).

Skrip beban tersedia, kapasitas aktual belum terukur. Periksa kembali pada revisi yang dikerjakan.

Rujukan — [scripts/load_test.py](../../../scripts/load_test.py), [app/biometrics/workers](../../../app/biometrics/workers)

## Ruang lingkup dan kontrak

Uji 50/50 dalam 10 menit pada lingkungan khusus dengan foto, verifikasi, GPS dan pemulihan serentak. Ukur antrean dan saturasi. Tidak termasuk penyempurnaan visual P2 atau distribusi massal.

Tidak mengusulkan endpoint baru dalam tiket ini.

## Aturan dari [spesifikasi](../spec.md)

- Q61 — Uji dengan data sintetis untuk 50/50, 1.000/300, 5.000/1.500 dan 10.000/3.000 pengguna terdaftar/transaksi absensi dalam 10 menit. Sertakan foto, wajah, GPS dan sinkronisasi serentak setelah gangguan. Ini sasaran uji.
- Q62 — Pertahankan FastAPI, PostgreSQL/PostGIS dan Redis. API menangani login, otorisasi, lokasi dan jadwal. Ukur kapasitas proses wajah khusus. Pisahkan bertahap pekerjaan notifikasi, laporan besar, foto nonkritis, rekap dan pembersihan terjadwal berdasarkan beban. Tunggu semua validasi wajib sebelum keputusan kehadiran.

## Uji dan kriteria penerimaan

- [ ] Cocokkan ID sebelum dan sesudah lonjakan, ukur latensi dan rasio teknis. Hentikan jika ada bukti hilang, kebocoran atau duplikasi.
- [ ] Lampirkan hasil yang dapat diulang sesuai [matriks](../test-matrix.md) dan [kriteria bersama](../acceptance-criteria.md).

## Risiko dan pemulihan

Hanya target uji terisolasi. Hentikan generator dan kurangi konkurensi bila jenuh.

Ikuti [prosedur perubahan](../implementation-plan.md) bila skema atau kontrak berubah.

## Bukti penyelesaian

Belum diverifikasi. Catat revisi, lingkungan, hasil aktual dibanding target, tautan artefak tersanitasi, risiko tersisa dan pemeriksa di [progres](../progress.md).

## Comments

Kontrak uji lokal · Gunakan API ASGI dalam proses, basis PostGIS sementara dan berkas bukti sementara. Siapkan 50 identitas sintetis dan sesi sah, tahan kiriman lalu lepaskan antrean bersama, batasi konkurensi, ukur waktu hingga respons dan rekonsiliasi ID serta isi bukti. Inferensi memakai layanan uji deterministik. Tanpa perubahan API atau skema.

[Uji lokal 24](../verification-24.md) lulus pada 50 pengguna sintetis, 50 transaksi unik dan 50 pengiriman ulang, tanpa kehilangan bukti atau transaksi ganda. P95 sejak pelepasan antrean 26,1218 detik. Kapasitas model nyata dan beban gabungan di lingkungan khusus belum terbukti.

Gelombang 11 · [Bukti HTTP dua proses dan Redis](../capacity-wave11.md). Hasil lokal belum mengesahkan kapasitas produksi.
