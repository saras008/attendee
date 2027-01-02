# Uji GPS, baterai, foto dan ruang penyimpanan

Status: needs-triage

P1 · Fase 4 · Penanggung jawab usulan — QA Android

Prasyarat langsung — [03](03-luring.md), [31](31-inti.md)

## Tujuan dan kondisi awal

Ikuti butir 22–24, 27 dalam [spesifikasi](../spec.md).

Kompresi adaptif dan watermark memiliki kontrak ADR 0025. Periksa kembali pada revisi yang dikerjakan.

Rujukan — [mobile/lib/core/media/image_compressor.dart](../../../mobile/lib/core/media/image_compressor.dart), [mobile/lib/features/proof/watermark.dart](../../../mobile/lib/features/proof/watermark.dart)

## Ruang lingkup dan kontrak

Profilkan kamera, RAM, baterai, kuota dan GPS. Tambahkan peringatan ruang dan estimasi unggah. Tidak termasuk perluasan produksi tanpa keputusan 35.

Tidak mengusulkan endpoint baru dalam tiket ini.

## Aturan dari [spesifikasi](../spec.md)

- Q22 — Gunakan GPS untuk verifikasi absensi, bukti kebersihan, patroli sesuai kebijakan, perjalanan aktif jika wajib dan SOS sesuai izin. Matikan secara bawaan di luar kerja. Pelacakan berkelanjutan perlu tujuan jelas, indikator aktif dan persetujuan.
- Q23 — Uji HP RAM 3 GB. Target P95 beranda ≤3 detik, kamera ≤2 detik, kompresi ≤3 detik. Target RAM normal ≤250 MB, unduhan per perangkat ≤50 MB dan tambahan konsumsi baterai ≤5 poin persentase selama 8 jam penggunaan ringan tanpa GPS terus-menerus.
- Q24 — Target rata-rata 250–500 KB per foto jika kualitas memungkinkan. Ikuti ADR 0025, jaga keterbacaan watermark dan kualitas verifikasi wajah. Tampilkan estimasi ukuran antrean. Jangan menunggu Wi-Fi untuk SOS atau absensi mendesak.
- Q27 — Peringatkan saat ruang tersisa <500 MB dan tandai kritis jika <150 MB. Tampilkan pemakaian per kegiatan dan bersihkan cache aman. Lindungi bukti tertunda. Tawarkan pengiriman daring langsung dengan peringatan jika arsip gagal tersimpan. Jangan klaim berhasil tanpa penyimpanan atau penerimaan server.
- Q69 — Uji Android lama RAM 2–3 GB, entry-level 3 GB, menengah 4–6 GB, tinggi 8 GB ke atas dan pembatas baterai agresif pada perangkat fisik yang mewakili pengguna. Konfirmasi dukungan Android 7 lewat pengujian.

## Uji dan kriteria penerimaan

- [ ] Uji potret dan lanskap, teks terbaca, 499 dan 149 MB serta ruang habis. Ukur Q23 dan Q24 pada HP fisik.
- [ ] Lampirkan hasil yang dapat diulang sesuai [matriks](../test-matrix.md) dan [kriteria bersama](../acceptance-criteria.md).

## Risiko dan pemulihan

Jangan hapus antrean atau menurunkan kualitas verifikasi. Pulihkan parameter kompresi yang telah lolos.

Ikuti [prosedur perubahan](../implementation-plan.md) bila skema atau kontrak berubah.

## Bukti penyelesaian

Belum diverifikasi. Catat revisi, lingkungan, hasil aktual dibanding target, tautan artefak tersanitasi, risiko tersisa dan pemeriksa di [progres](../progress.md).

## Comments

Kontrak sebelum perubahan · Pakai kanal Android proof_storage/freeBytes. Tampilkan tingkat ruang sebelum foto dan di Bukti Saya, estimasi byte JPEG yang belum dikonfirmasi dari metadata arsip pemilik. Cache pratinjau di RAM dapat dibersihkan tanpa akses berkas. Batalkan GPS saat pratinjau tidak aktif. Pertahankan rasio sisi saat kompresi adaptif, batas dan kualitas ADR 0025, tanpa mengubah bukti wajah asli. Tanpa endpoint baru.

[Hasil tes dan cara mengukur perangkat](../verification-09.md).

Gelombang 8 · [Alat profil perjalanan](../p1-wave8.md) memisahkan beban GPS aktif dari pengujian ringan delapan jam. Pengukuran fisik tetap terbuka.
