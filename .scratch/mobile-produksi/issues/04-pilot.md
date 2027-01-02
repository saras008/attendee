# Ukur hasil pilot lapangan

Status: ready-for-human

P0 · Fase 8 · Penanggung jawab usulan — Operasional + QA

Prasyarat langsung — [34](34-izin-pilot.md)

## Tujuan dan kondisi awal

Uji shift malam dan jaringan buruk. Ukur stabilitas, keberhasilan absensi, waktu sinkronisasi, dan kehilangan bukti per lokasi tanpa menyimpan data pribadi dalam log.

Lihat [spesifikasi pilot](../spec.md).

Masa transisi perangkat berbeda dari durasi pilot. Periksa kembali pada revisi yang dikerjakan.

Rujukan — [docs/adr/0012-migrasi-perangkat-dan-gangguan-layanan.md](../../../docs/adr/0012-migrasi-perangkat-dan-gangguan-layanan.md)

## Ruang lingkup dan kontrak

Jalankan tahapan pilot hanya setelah izin 34. Catat peserta, lokasi, build, pembilang, penyebut dan insiden per hari. Tidak termasuk penyempurnaan visual P2 atau distribusi massal.

Tidak mengusulkan endpoint baru dalam tiket ini.

## Aturan dari [spesifikasi](../spec.md)

- Q6 — Uji selama 14 hari di 1–2 lokasi dengan sekitar 20–50 petugas, termasuk shift malam dan jaringan buruk. Bedakan durasi pilot dari masa transisi pendaftaran dalam ADR 0012.
- Q18 — Ukur semua indikator dan ambang pada [kriteria penerimaan](../acceptance-criteria.md).
- Q75 — Terapkan klasifikasi SEV-1 hingga SEV-4 dan waktu respons di [register risiko](../risk-register.md). Tidak boleh ada SEV-1/2 terbuka saat peluncuran massal.
- Q76 — Pilot hari 1–3 sebanyak 5–10 petugas, hari 4–7 sebanyak 15–25 dan hari 8–14 sebanyak 20–50 di 1–2 lokasi. Hentikan perluasan saat insiden kritis.
- Q77 — Supervisor mencatat gangguan dan bukti, pihak independen menyetujui kehadiran darurat, HR merekonsiliasi sebelum dampak penggajian. Cegah duplikasi dan audit pengecualian.

## Uji dan kriteria penerimaan

- [ ] Bandingkan semua shift dengan catatan server dan antrean. Simulasikan gangguan, verifikasi persetujuan independen dan rekonsiliasi sebelum payroll.
- [ ] Lampirkan hasil yang dapat diulang sesuai [matriks](../test-matrix.md) dan [kriteria bersama](../acceptance-criteria.md).

## Risiko dan pemulihan

Hentikan penambahan peserta bila ada insiden berat. Gunakan prosedur darurat dan batasi akses laporan.

Ikuti [prosedur perubahan](../implementation-plan.md) bila skema atau kontrak berubah.

## Bukti penyelesaian

Belum diverifikasi. Catat revisi, lingkungan, hasil aktual dibanding target, tautan artefak tersanitasi, risiko tersisa dan pemeriksa di [progres](../progress.md).

## Comments

Kontrak sebelum implementasi · Alat lokal membaca izin 34 dan ekspor agregat 32 per hari, memeriksa organisasi, lokasi, build, tahapan peserta, catatan shift dan bukti rekonsiliasi. Tidak mengaktifkan pilot dan tidak mengumpulkan data lapangan. Tahan bila izin, data atau bukti tidak lengkap.

Alat evaluasi dan uji lokal tersedia di [verifikasi 04](../verification-04.md). Bukti operasional dan keputusan manusia tetap terbuka.

Gelombang 8 · [Pengujian pergantian hari dan rekaman shift malam](../p0-wave8.md) lulus lokal. Observasi lapangan tetap terbuka.

[Gelombang 15](../regression-wave15.md) · Jendela sebelum izin ditolak. Bukti 14 hari lapangan tetap diperlukan.
