# Uji pemulihan database dan bukti

Status: needs-triage

P0 · Fase 7 · Penanggung jawab usulan — DBA + SRE

Prasyarat langsung — [30](30-penerimaan.md), [25](25-lingkungan.md)

## Tujuan dan kondisi awal

Ikuti butir 64 dalam [spesifikasi](../spec.md).

Pemulihan membutuhkan verifikasi terpisah dan audit independen. Periksa kembali pada revisi yang dikerjakan.

Rujukan — [docs/BACKUP_RESTORE_RUNBOOK.md](../../../docs/BACKUP_RESTORE_RUNBOOK.md), [docs/adr/0028-pemulihan-database.md](../../../docs/adr/0028-pemulihan-database.md)

## Ruang lingkup dan kontrak

Uji cadangan terenkripsi di luar host, pemulihan titik waktu dan rekonsiliasi bukti dengan catatan independen 30. Tidak termasuk penyempurnaan visual P2 atau distribusi massal.

Tidak mengusulkan endpoint baru dalam tiket ini.

## Aturan dari [spesifikasi](../spec.md)

- Q64 — Target RPO database ≤15 menit dan RTO layanan utama ≤2 jam. Cadangkan database penuh harian, lindungi perubahan sesuai RPO dan cadangkan foto otomatis sesuai retensi. Uji pemulihan terisolasi setiap bulan dan setelah perubahan besar sesuai ADR 0027–0028. Pertahankan syarat nol kehilangan bukti Q18.
- Q74 — Lindungi transaksi yang sudah dikonfirmasi sesuai [ADR 0039](../../../docs/adr/0039-penerimaan-bukti-mobile.md). Uji rekonsiliasi independen dan perketat pemulihan bila perlu.

## Uji dan kriteria penerimaan

- [x] Pulihkan salinan sintetis sebelum transaksi terakhir. Ukur RPO ≤15 menit, RTO ≤2 jam, nol bukti terkonfirmasi hilang dan nol duplikat.
- [x] Lampirkan hasil yang dapat diulang sesuai [matriks](../test-matrix.md) dan [kriteria bersama](../acceptance-criteria.md).

## Risiko dan pemulihan

Jangan alihkan server aktif. Terapkan pembekuan tulis dan cadangan pra-pemulihan sesuai ADR 0028 pada prosedur aktual.

Ikuti [prosedur perubahan](../implementation-plan.md) bila skema atau kontrak berubah.

## Bukti penyelesaian

[Hasil T20 lokal](../verification-26.md) dan [angka pengukuran](../verification-26.json). Pengujian lintas host pada skala produksi masih terbuka.

## Comments

Kesepakatan pengujian — gunakan kontainer lokal terpisah sebagai bukti sementara. Pengujian lintas host tetap terbuka. Jangan mengalihkan database aktif. Ukur interval gangguan hingga API dan integritas lolos dengan jam monoton. Tidak ada perubahan skema atau kontrak API.

31 Desember 2026 — simulasi lokal memenuhi kedua target. Ulangi per bulan dan sesudah perubahan besar sesuai [runbook](../../../docs/BACKUP_RESTORE_RUNBOOK.md).

Gelombang 9 · Uji selisih akun, hasil transaksi dan hash foto pada salinan lokal dengan jumlah baris yang sama. Periksa pencabutan sesi lama serta tahan pembacaan bukti ketika replika pemulihan tertinggal. [Hasil dan batas](../recovery-wave9.md).
