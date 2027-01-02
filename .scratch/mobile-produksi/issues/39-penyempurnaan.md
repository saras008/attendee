# Sempurnakan tema dan evaluasi iOS

Status: needs-triage

P2 · Fase 5 · Penanggung jawab usulan — Produk + UX

Prasyarat langsung — [09](09-performa.md), [18](18-identitas.md)

## Tujuan dan kondisi awal

Prioritas awal Android, evaluasi iOS menyusul stabilisasi. Periksa kembali pada revisi yang dikerjakan.

Rujukan — [mobile/lib/app/theme](../../../mobile/lib/app/theme)

## Ruang lingkup dan kontrak

Sempurnakan mode gelap dan identitas organisasi. Buat kajian kelayakan iOS setelah stabilisasi Android. Tidak termasuk perubahan alur inti pilot.

Tidak mengusulkan endpoint baru dalam tiket ini.

## Aturan dari [spesifikasi](../spec.md)

- Q2 — Prioritaskan Android termasuk perangkat RAM 3 GB. Evaluasi iOS setelah Android stabil.
- Q33 — Gunakan identitas organisasi, latar terang, mode gelap, teks mengikuti ukuran sistem, tombol besar, ikon berlabel, animasi ringan dan tata letak satu tangan. Sertakan teks dan ikon untuk setiap warna status.
- Q48 — Gunakan satu aplikasi dengan logo, nama, warna tervalidasi kontras, kontak HR, bantuan operasional, nomor darurat per lokasi dan pengumuman organisasi. Pertahankan navigasi dan standar keamanan bersama.
- Q68 — Pertahankan Flutter, FastAPI, PostgreSQL/PostGIS, Redis, Next.js dan penyimpanan saat ini. Refaktor bertahap berdasarkan pengukuran.

## Uji dan kriteria penerimaan

- [ ] Uji perbesaran teks dan penggunaan malam. Catat kesenjangan perangkat, distribusi dan biaya iOS tanpa memulai porting.
- [x] Lampirkan hasil yang dapat diulang sesuai [matriks](../test-matrix.md) dan [kriteria bersama](../acceptance-criteria.md).

## Risiko dan pemulihan

Pertahankan tema bawaan dan jangan ubah kebijakan platform.

Ikuti [prosedur perubahan](../implementation-plan.md) bila skema atau kontrak berubah.

## Bukti penyelesaian

[Verifikasi otomatis dan kajian awal iOS](../verification-39.md). UAT malam dan keputusan setelah stabilisasi Android masih terbuka.

## Comments

Kontrak gelombang 6 — Warna organisasi berasal dari MobileBrand, kecerahan mengikuti sistem pada navigasi, jadwal, absensi, aktivitas dan profil. Pertahankan palet terang layar khusus pilot. Kajian iOS awal tanpa porting dan tanpa perubahan API.

Gelombang 8 · [Pengujian malam](../p1-wave8.md) mencakup lima beranda, kamera simulasi, teks 200% dan perubahan tema saat kamera terbuka. Uji fisik tetap terbuka. Tidak ada porting iOS.
