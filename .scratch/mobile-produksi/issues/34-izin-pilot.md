# Putuskan kesiapan memulai pilot

Status: ready-for-human

P0 · Fase 7 · Penanggung jawab usulan — Pemilik produk + Operasional

Prasyarat langsung — [33](33-uat.md), [29](29-privasi.md)

## Tujuan dan kondisi awal

Persetujuan rancangan belum membuktikan kesiapan lingkungan. Periksa kembali pada revisi yang dikerjakan.

Rujukan — [docs/PRODUCTION_DEPLOYMENT.md](../../../docs/PRODUCTION_DEPLOYMENT.md)

## Ruang lingkup dan kontrak

Kumpulkan bukti checklist pra-pilot termasuk kesiapan perangkat produksi terbatas, kontak darurat, petugas piket dan fallback. Tidak termasuk penyempurnaan visual P2 atau distribusi massal.

Tidak mengusulkan endpoint baru dalam tiket ini.

## Aturan dari [spesifikasi](../spec.md)

- Q66 — P0 wajib sebelum pilot, P1 sebelum peluncuran massal dan P2 untuk penyempurnaan. Lihat [roadmap](../roadmap.md) untuk batas tiap tahap.
- Q73 — Pertahankan pembatasan biometrik produksi hingga persetujuan, retensi, penghapusan, penahanan sah, validasi wajah, keaktifan dan alternatif operasional terbukti sesuai [panduan produksi](../../../docs/PRODUCTION_HARDENING.md).
- Q75 — Terapkan klasifikasi SEV-1 hingga SEV-4 dan waktu respons di [register risiko](../risk-register.md). Tidak boleh ada SEV-1/2 terbuka saat peluncuran massal.
- Q77 — Supervisor mencatat gangguan dan bukti, pihak independen menyetujui kehadiran darurat, HR merekonsiliasi sebelum dampak penggajian. Cegah duplikasi dan audit pengecualian.
- Q78 — Kumpulkan persetujuan Engineering, QA, Infrastruktur, Keamanan dan privasi, HR, Operasional serta keputusan akhir pemilik produk dengan bukti.

## Uji dan kriteria penerimaan

- [x] Simulasikan keputusan tunda dengan satu bukti hilang. Catat versi, lokasi, batas peserta, penanggung jawab dan keputusan tertulis.
- [x] Lampirkan hasil yang dapat diulang sesuai [matriks](../test-matrix.md) dan [kriteria bersama](../acceptance-criteria.md).

## Risiko dan pemulihan

Tanpa persetujuan, tahan aktivasi. Jangan membuka registrasi global.

Ikuti [prosedur perubahan](../implementation-plan.md) bila skema atau kontrak berubah.

## Bukti penyelesaian

[Pemeriksaan lokal dan simulasi](../verification-34.md) lulus. [Keputusan aktual](../decision-34.json) tetap tahan sampai bukti lapangan dan persetujuan manusia lengkap.

## Comments

Kontrak sebelum implementasi · Pemeriksa lokal membaca register bukti tersanitasi, pasangan staging 01 serta CSV asli 33. Hasil JSON tunda menjadi bawaan. Tujuh rujukan keputusan Q78 harus terikat ke sidik lingkup, versi dan bukti yang sama. Keputusan akhir pemilik produk dicatat setelah fungsi lain. Keluaran untuk 04 berisi decision, blockers, organization, sites, owner, max_participants, candidate, build, version, scope_sha256, approval_ref, approved_at. Tanpa API baru, aktivasi atau pengiriman.

[Gelombang 15](../regression-wave15.md) · Waktu izin terikat keputusan produk. Perubahan bukti membatalkan persetujuan simulasi.
