# Satukan notifikasi dan periksa akses tujuan

Status: needs-triage

P1 · Fase 5 · Penanggung jawab usulan — Android

Prasyarat langsung — [22](22-push.md), [06](06-navigasi.md)

## Tujuan dan kondisi awal

Ikuti butir 45 dalam [spesifikasi](../spec.md).

Kotak masuk komando tersedia. Periksa kembali pada revisi yang dikerjakan.

Rujukan — [mobile/lib/features/guard_notifications](../../../mobile/lib/features/guard_notifications), [mobile/test/features/guard_notifications](../../../mobile/test/features/guard_notifications)

## Ruang lingkup dan kontrak

Satukan enam kategori Q45 dengan preferensi pengingat biasa dan tautan berizin. Tidak termasuk perluasan produksi tanpa keputusan 35.

Gunakan kontrak yang ada. Catat setiap perubahan payload, otorisasi, kesalahan dan kompatibilitas sebelum implementasi.

## Aturan dari [spesifikasi](../spec.md)

- Q45 — Satukan notifikasi darurat, kehadiran, penugasan, pekerjaan, persetujuan dan sistem. Periksa kewenangan saat membuka tujuan. Pengguna mengatur pengingat biasa. Ikuti kebijakan perusahaan dan izin sistem untuk keamanan dan darurat.

## Uji dan kriteria penerimaan

- [ ] Uji notifikasi ganda, terlambat, izin OS ditolak dan akses dicabut. Riwayat tetap tersedia sesuai lingkup.
- [ ] Lampirkan hasil yang dapat diulang sesuai [matriks](../test-matrix.md) dan [kriteria bersama](../acceptance-criteria.md).

## Risiko dan pemulihan

Samarkan tampilan terkunci. Pertahankan kotak masuk server saat push dinonaktifkan.

Ikuti [prosedur perubahan](../implementation-plan.md) bila skema atau kontrak berubah.

## Bukti penyelesaian

Belum diverifikasi. Catat revisi, lingkungan, hasil aktual dibanding target, tautan artefak tersanitasi, risiko tersisa dan pemeriksa di [progres](../progress.md).

## Comments

Kontrak sebelum implementasi · GET /admin/attendance-policies/notices menambahkan category dari awalan event, tanpa membuka event mentah, tautan atau ID sumber. Klien lama tetap membaca message. Gabungkan dengan GET /guard/notifications memakai identitas sumber dan ID. Tautan berasal dari daftar aplikasi, periksa kembali GET /auth/permissions dan /config/mobile sebelum membuka tujuan. Pembatasan organisasi, sesi dan akses tetap diterapkan API. Pengingat pulang biasa memakai pengaturan kanal Android, tanpa mengubah SOS.

[Hasil dan batas verifikasi](../verification-16.md).
