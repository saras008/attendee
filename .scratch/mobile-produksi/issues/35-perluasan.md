# Putuskan perluasan produksi bertahap

Status: ready-for-human

P1 · Fase 8 · Penanggung jawab usulan — Pemilik produk

Prasyarat langsung — [04](04-pilot.md), [09](09-performa.md), [13](13-bantuan.md), [14](14-absensi-pribadi.md), [15](15-aktivitas.md), [16](16-notifikasi.md), [17](17-panduan.md), [21](21-peringatan.md), [27](27-rilis.md), [38](38-skala.md)

## Tujuan dan kondisi awal

Perluasan memerlukan hasil pilot dan kesiapan P1. Periksa kembali pada revisi yang dikerjakan.

Rujukan — [docs/PRODUCTION_DEPLOYMENT.md](../../../docs/PRODUCTION_DEPLOYMENT.md)

## Ruang lingkup dan kontrak

Kumpulkan tujuh persetujuan Q78 per kandidat. Tinjau indikator setiap tahap 5/20/50/100% dan batas kapasitas teruji. Tidak termasuk perluasan produksi tanpa keputusan 35.

Tidak mengusulkan endpoint baru dalam tiket ini.

## Aturan dari [spesifikasi](../spec.md)

- Q18 — Ukur semua indikator dan ambang pada [kriteria penerimaan](../acceptance-criteria.md).
- Q29 — Uji internal lalu pilot tertutup, kemudian perluas 5%, 20%, 50%, 100%. Hentikan perluasan bila crash meningkat, bukti hilang atau ada masalah autentikasi dan absensi. Sediakan penonaktifan fitur dari server dengan kontrol keamanan tetap berlaku.
- Q75 — Terapkan klasifikasi SEV-1 hingga SEV-4 dan waktu respons di [register risiko](../risk-register.md). Tidak boleh ada SEV-1/2 terbuka saat peluncuran massal.
- Q78 — Kumpulkan persetujuan Engineering, QA, Infrastruktur, Keamanan dan privasi, HR, Operasional serta keputusan akhir pemilik produk dengan bukti.

## Uji dan kriteria penerimaan

- [ ] Tahan bila bukti tidak lengkap, SEV-1/2 terbuka atau Q18 gagal. Simulasikan penghentian distribusi dan pemulihan layanan.
- [ ] Lampirkan hasil yang dapat diulang sesuai [matriks](../test-matrix.md) dan [kriteria bersama](../acceptance-criteria.md).

## Risiko dan pemulihan

Jangan menurunkan kontrol keamanan. Catat keputusan per tahap dan status antrean sebelum melanjutkan.

Ikuti [prosedur perubahan](../implementation-plan.md) bila skema atau kontrak berubah.

## Bukti penyelesaian

Belum diverifikasi. Catat revisi, lingkungan, hasil aktual dibanding target, tautan artefak tersanitasi, risiko tersisa dan pemeriksa di [progres](../progress.md).

## Comments

Kontrak sebelum implementasi · Evaluasi lokal mengikat hasil pilot 04 ke kandidat, referensi bukti prasyarat, kapasitas teruji dan keputusan tertulis tujuh fungsi. Tahapan 5/20/50/100 berjalan berurutan, rekomendasi hanya untuk peninjauan. Tidak ada publikasi, perubahan API atau distribusi otomatis.

Alat evaluasi dan uji lokal tersedia di [verifikasi 35](../verification-35.md). Bukti operasional dan keputusan manusia tetap terbuka.

Gelombang 8 · [Pemeriksaan duplikasi](../p1-wave8.md) meliputi periode pilot dan keempat tahap distribusi. Struktur input dan kewenangan distribusi tetap sama. Kode penghalang tambahan stage_<persentase>:cross_stage_duplicate menahan peninjauan bila bukti yang sama muncul pada dua periode.

[Gelombang 15](../regression-wave15.md) · Bukti sebelum izin menahan perluasan. Keputusan aktual menunggu pilot dan kapasitas.
