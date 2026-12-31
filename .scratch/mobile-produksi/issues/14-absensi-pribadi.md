# Sederhanakan absensi, bukti dan kalender

Status: needs-triage

P1 · Fase 4 · Penanggung jawab usulan — Android

Prasyarat langsung — [31](31-inti.md)

## Tujuan dan kondisi awal

Ikuti butir 37–39 dalam [spesifikasi](../spec.md).

Riwayat sudah ada, beberapa penugasan per hari sah. Periksa kembali pada revisi yang dikerjakan.

Rujukan — [mobile/lib/features/attendance/presentation/attendance_history_screen.dart](../../../mobile/lib/features/attendance/presentation/attendance_history_screen.dart), [app/attendance/services/calendar.py](../../../app/attendance/services/calendar.py)

## Ruang lingkup dan kontrak

Tambahkan kalender dan pengajuan koreksi dari bukti per penugasan. Pertahankan alur ringkas Q37. Tidak termasuk perluasan produksi tanpa keputusan 35.

Gunakan kontrak yang ada. Catat setiap perubahan payload, otorisasi, kesalahan dan kompatibilitas sebelum implementasi.

## Aturan dari [spesifikasi](../spec.md)

- Q37 — Alur normal terdiri dari tekan absen, verifikasi wajah dan lokasi, lalu konfirmasi foto dan kirim. Otomatiskan pemeriksaan kesiapan. Target maksimal 15 detik dengan jaringan dan pencahayaan baik.
- Q38 — Tampilkan waktu setempat, lokasi, shift, status kehadiran, verifikasi, pengiriman, nomor dan akses bukti. Bedakan penyimpanan lokal, penerimaan server dan hasil pemeriksaan.
- Q39 — Sediakan kalender dan daftar pribadi dengan rincian, status, bukti dan pengajuan koreksi per penugasan termasuk beberapa shift pada satu tanggal. Ikuti ADR 0006 dan keputusan server untuk Alpa.

## Uji dan kriteria penerimaan

- [ ] Uji dua shift dalam satu hari, tengah malam, penolakan dan tinjauan. Nomor bukti harus tetap sama saat sinkronisasi.
- [ ] Lampirkan hasil yang dapat diulang sesuai [matriks](../test-matrix.md) dan [kriteria bersama](../acceptance-criteria.md).

## Risiko dan pemulihan

Status Alpa hanya dari server. Pertahankan daftar riwayat ketika kalender dinonaktifkan.

Ikuti [prosedur perubahan](../implementation-plan.md) bila skema atau kontrak berubah.

## Bukti penyelesaian

Belum diverifikasi. Catat revisi, lingkungan, hasil aktual dibanding target, tautan artefak tersanitasi, risiko tersisa dan pemeriksa di [progres](../progress.md).

## Comments

Kontrak sebelum perubahan · Gunakan GET /attendance/records/me dengan date_from dan date_to memakai tanggal bertugas, page dan page_size. GET /attendance/records/{id}/timeline memuat peristiwa dan koreksi khusus ID catatan. Pengajuan jam pulang tetap melalui POST checkout-corrections sesuai batas izin server. Kasus lain dapat dimintakan pemeriksaan lewat tiket bantuan kategori attendance dengan nomor catatan, tanpa mengakses endpoint koreksi supervisor. Tidak ada perubahan payload, hak akses, penyimpanan atau skema. Kalender opsional dan kesalahan jaringan tidak menghapus daftar.

Pembaruan kontrak · Saat pengerjaan, API klarifikasi dan formulir Android tersedia di ruang kerja. Gunakan jalur resmi /attendance/clarifications dengan record_id untuk koreksi lain agar server menentukan penugasan dan batas pengajuan. Draf bantuan tidak diperlukan.

[Hasil lokal, langkah ulang dan batas verifikasi](../verification-14.md) · 15 tes Flutter terfokus lulus, analisis enam berkas bersih.
