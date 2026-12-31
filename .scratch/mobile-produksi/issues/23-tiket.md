# Hubungkan laporan petugas ke pusat bantuan

Status: needs-triage

P1 · Fase 5 · Penanggung jawab usulan — Web + API

Prasyarat langsung — [20](20-akses.md)

## Tujuan dan kondisi awal

Ikuti butir 60 dalam [spesifikasi](../spec.md).

Siklus tiket bantuan internal perlu dibedakan dari persetujuan absensi. Periksa kembali pada revisi yang dikerjakan.

Rujukan — [frontend/src/app/(portal)](../../../frontend/src/app/(portal)), [app/api/v1](../../../app/api/v1)

## Ruang lingkup dan kontrak

Usulkan operasi buat, daftar, detail, balas dan ubah status dengan nomor, kategori, pemilik, prioritas dan riwayat Q60. Tidak termasuk perluasan produksi tanpa keputusan 35.

Gunakan kontrak yang ada. Catat setiap perubahan payload, otorisasi, kesalahan dan kompatibilitas sebelum implementasi.

## Aturan dari [spesifikasi](../spec.md)

- Q60 — Hubungkan laporan masalah ke pusat bantuan internal. Catat kategori, prioritas, penanggung jawab, komunikasi dan waktu penyelesaian. Status meliputi Baru, Ditugaskan, Diproses, Menunggu petugas, Selesai dan Dibuka kembali. Pisahkan dari koreksi dan SOS.

## Uji dan kriteria penerimaan

- [x] Jalankan enam status termasuk buka kembali, pengiriman ulang dan akses pihak lain. Pastikan tiket tidak membuat koreksi atau SOS.
- [x] Lampirkan hasil yang dapat diulang sesuai [matriks](../test-matrix.md) dan [kriteria bersama](../acceptance-criteria.md).

## Risiko dan pemulihan

Migrasi aditif dengan batas organisasi. Matikan penulisan baru dan pertahankan riwayat.

Ikuti [prosedur perubahan](../implementation-plan.md) bila skema atau kontrak berubah.

## Bukti penyelesaian

[Hasil pengujian lokal dan batas cakupan](../verification-23.md). Penutupan formal menunggu tiket 20.

## Comments

Kontrak aditif sebelum coding · /api/v1/support/tickets. GET daftar dan /{id} untuk pelapor, queue=true untuk petugas penanganan web. POST buat (category, message, app_version opsional), /{id}/replies (message), /{id}/status (status, priority opsional, message). Semua POST memakai request_id UUID stabil per operasi, perubahan menyertakan revision. Pengambilan menetapkan pemilik dari sesi. Penanganan memerlukan Super Admin atau izin SUPPORT_HANDLERS per organisasi dan peran HR organisasi/supervisor sesuai lingkup tiket 20. MFA baru untuk tindakan penanganan. 403 izin, 404 objek di luar lingkup, 409 konflik, 422 format, 503 penulisan dimatikan. Tidak mengubah API lama atau menerima lampiran diagnostik.
