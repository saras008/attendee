# Kirim notifikasi Android melalui FCM

Status: needs-triage

P1 · Fase 5 · Penanggung jawab usulan — API + Android

Prasyarat langsung — [25](25-lingkungan.md), [08](08-keamanan.md)

## Tujuan dan kondisi awal

Ikuti butir 59 dalam [spesifikasi](../spec.md).

Jalur SOS langsung harus tetap mandiri. Periksa kembali pada revisi yang dikerjakan.

Rujukan — [docs/adr/0038-notifikasi-android.md](../../../docs/adr/0038-notifikasi-android.md), [mobile/lib/features/guard_notifications](../../../mobile/lib/features/guard_notifications)

## Ruang lingkup dan kontrak

Daftarkan token FCM per instalasi, rotasi dan cabut saat logout. Antrekan ID peristiwa dan pesan umum, baca detail dengan sesi sah. Tidak termasuk perluasan produksi tanpa keputusan 35.

Gunakan kontrak yang ada. Catat setiap perubahan payload, otorisasi, kesalahan dan kompatibilitas sebelum implementasi.

## Aturan dari [spesifikasi](../spec.md)

- Q59 — Gunakan FCM sesuai ADR 0038.

## Uji dan kriteria penerimaan

- [ ] Uji token berubah, logout, pengiriman ulang, layanan FCM gagal dan peristiwa lintas akun. Riwayat server tetap utuh.
- [ ] Lampirkan hasil yang dapat diulang sesuai [matriks](../test-matrix.md) dan [kriteria bersama](../acceptance-criteria.md).

## Risiko dan pemulihan

Rahasiakan token. Hentikan worker push tanpa membuang riwayat.

Ikuti [prosedur perubahan](../implementation-plan.md) bila skema atau kontrak berubah.

## Bukti penyelesaian

Belum diverifikasi. Catat revisi, lingkungan, hasil aktual dibanding target, tautan artefak tersanitasi, risiko tersisa dan pemeriksa di [progres](../progress.md).

## Comments

Kontrak sebelum perubahan · POST /devices/push dengan token dan DELETE /devices/push tanpa payload mengembalikan 204 untuk sesi mobile terikat. Otorisasi menurut keluarga sesi aktif dan organisasi server, tanpa parameter akun. Tolak sesi lain, konfigurasi nonaktif dan token tidak sah. Simpan token terenkripsi per ikatan dan hapus saat logout. Gunakan antrean PolicyNotice yang sudah mendukung push_pending. FCM HTTP v1 hanya mengirim ID acak pemberitahuan dan teks umum. Detail tetap melalui GET /admin/attendance-policies/notices setelah autentikasi. Pertahankan SOS langsung dan jalur lama bila FCM dimatikan. SDK dan worker baru mati secara bawaan.

[Verifikasi lokal, konfigurasi dan batas pengujian](../verification-22.md).
