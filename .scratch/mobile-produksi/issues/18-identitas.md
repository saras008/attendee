# Terapkan identitas organisasi dan kontak lokasi

Status: needs-triage

P2 · Fase 5 · Penanggung jawab usulan — Android + Web

Prasyarat langsung — [19](19-konfigurasi.md), [06](06-navigasi.md)

## Tujuan dan kondisi awal

Ikuti butir 48 dalam [spesifikasi](../spec.md).

Tema aplikasi tersedia. Periksa kembali pada revisi yang dikerjakan.

Rujukan — [mobile/lib/app/theme/app_theme.dart](../../../mobile/lib/app/theme/app_theme.dart)

## Ruang lingkup dan kontrak

Terapkan logo, nama, warna dan kontak dari konfigurasi efektif. Validasi kontras dan gunakan tema bawaan jika aset gagal. Tidak termasuk perubahan alur inti pilot.

Tidak mengusulkan endpoint baru dalam tiket ini.

## Aturan dari [spesifikasi](../spec.md)

- Q48 — Gunakan satu aplikasi dengan logo, nama, warna tervalidasi kontras, kontak HR, bantuan operasional, nomor darurat per lokasi dan pengumuman organisasi. Pertahankan navigasi dan standar keamanan bersama.

## Uji dan kriteria penerimaan

- [ ] Ganti organisasi dan lokasi, uji warna sulit dibaca, logo rusak dan mode gelap. Kontak tidak boleh tertukar.
- [ ] Lampirkan hasil yang dapat diulang sesuai [matriks](../test-matrix.md) dan [kriteria bersama](../acceptance-criteria.md).

## Risiko dan pemulihan

Bersihkan cache branding saat akun berubah. Pertahankan nomor darurat sah saat tema gagal.

Ikuti [prosedur perubahan](../implementation-plan.md) bila skema atau kontrak berubah.

## Bukti penyelesaian

Belum diverifikasi. Catat revisi, lingkungan, hasil aktual dibanding target, tautan artefak tersanitasi, risiko tersisa dan pemeriksa di [progres](../progress.md).

## Comments

Kontrak sebelum implementasi · Perluasan revisi konfigurasi yang ada. Pada organisasi, branding tetap nama, brand_color berupa #RRGGBB dengan rasio minimal 4,5 terhadap putih, brand_logo berupa PNG base64 statis maksimal 24 KiB dan 256 × 256, hr_phone nomor kontak. Pada lokasi, operations_phone mengikuti aturan emergency dan ditiadakan bila penempatan ambigu. Tidak ada URL gambar eksternal, endpoint atau migrasi baru. Pengumuman tetap pada modul organisasi yang sudah ada. Kontak tidak bergantung pada validitas logo.

[Verifikasi identitas organisasi, kontak dan batas UAT](../verification-18.md).
