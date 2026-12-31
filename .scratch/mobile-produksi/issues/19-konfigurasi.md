# Kelola dan simulasikan pengaturan mobile

Status: needs-triage

P1 · Fase 2 · Penanggung jawab usulan — API + Web

Prasyarat langsung — [20](20-akses.md)

## Tujuan dan kondisi awal

Ikuti butir 49–52 dalam [spesifikasi](../spec.md).

Flag global Redis belum mewakili konfigurasi tiap organisasi. Periksa kembali pada revisi yang dikerjakan.

Rujukan — [app/core/feature_flags.py](../../../app/core/feature_flags.py), [app/api/v1/config.py](../../../app/api/v1/config.py)

## Ruang lingkup dan kontrak

Usulkan konfigurasi efektif berisi nilai, sumber, versi dan waktu aktivasi. Sediakan pratinjau dampak, riwayat dan pemulihan. Tidak termasuk perluasan produksi tanpa keputusan 35.

Gunakan kontrak yang ada. Catat setiap perubahan payload, otorisasi, kesalahan dan kompatibilitas sebelum implementasi.

## Aturan dari [spesifikasi](../spec.md)

- Q49 — Satukan ringkasan, pengaturan, perangkat, versi, kesehatan, sinkronisasi, notifikasi, laporan masalah dan riwayat perubahan di menu web Aplikasi Mobile. Gunakan kembali layanan dan halaman yang ada.
- Q50 — Server membatasi fitur menurut batas platform, aktivasi organisasi, layanan, lokasi, kewenangan dan keadaan operasional. Cakup absensi, patroli, kebersihan, Driver, tamu, cuti, SOS, pengumuman dan koreksi. Aktivasi tidak melonggarkan keamanan.
- Q51 — Tampilkan sumber nilai dari platform, organisasi, lokasi atau layanan dan penugasan sesuai jenis pengaturan. Versi minimum milik platform, branding milik organisasi, nomor darurat milik lokasi. Ikuti ADR 0014 untuk absensi.
- Q52 — Sebelum penerapan, tampilkan perubahan dan dampaknya pada petugas, lokasi dan penugasan. Simpan versi, alasan, waktu aktivasi dan riwayat. Periksa kewenangan saat memulihkan versi sebelumnya.

## Uji dan kriteria penerimaan

- [x] Uji pewarisan, konflik revisi, dua organisasi dan perubahan saat sesi aktif. Batas platform dan ADR 0014 selalu berlaku.
- [x] Lampirkan hasil yang dapat diulang sesuai [matriks](../test-matrix.md) dan [kriteria bersama](../acceptance-criteria.md).

## Risiko dan pemulihan

Migrasi aditif dengan nilai awal kompatibel. Pisahkan cache per lingkup dan pulihkan versi melalui audit.

Ikuti [prosedur perubahan](../implementation-plan.md) bila skema atau kontrak berubah.

## Bukti penyelesaian

[Hasil verifikasi lokal dan batas cakupan](../verification-19.md). Penutupan formal menunggu tiket 20.

## Comments

Kontrak aditif sebelum implementasi (0103). GET /api/v1/admin/mobile-config/scopes dan GET /api/v1/admin/mobile-config?scope=… untuk Super Admin atau HR organisasi sesuai tiket 20. POST /preview menerima scope, revisi dasar, values lengkap atau restore, alasan. POST /apply menambah sidik pratinjau, memeriksa ulang lingkup, MFA dan konflik sebelum menambah versi aktif langsung beserta audit. GET /api/v1/config/mobile untuk personel sendiri. 403 akses/MFA/fitur dibatasi, 404 lingkup atau versi tak tersedia, 409 revisi atau dampak berubah, 422 nilai tidak sah. Tanpa cache. Nilai kosong mewarisi perilaku lama. Flag Redis, otorisasi operasi dan kebijakan ADR 0014 tidak dapat ditimpa.
