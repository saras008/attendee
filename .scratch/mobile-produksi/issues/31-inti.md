# Verifikasi jadwal, absensi dan bukti inti

Status: needs-triage

P0 · Fase 4 · Penanggung jawab usulan — Android + QA

Prasyarat langsung — [03](03-luring.md), [05](05-absensi.md)

## Tujuan dan kondisi awal

Jadwal dan absensi sudah memiliki layar masing-masing. Periksa kembali pada revisi yang dikerjakan.

Rujukan — [mobile/lib/features/team_schedule/presentation/team_schedule_screen.dart](../../../mobile/lib/features/team_schedule/presentation/team_schedule_screen.dart), [mobile/lib/features/attendance](../../../mobile/lib/features/attendance)

## Ruang lingkup dan kontrak

Pastikan peserta dapat menemukan penugasan aktif, absen tiga langkah dan membuka bukti tanpa kalender baru. Tidak termasuk penyempurnaan visual P2 atau distribusi massal.

Gunakan kontrak yang ada. Catat setiap perubahan payload, otorisasi, kesalahan dan kompatibilitas sebelum implementasi.

## Aturan dari [spesifikasi](../spec.md)

- Q1 — Security, Cleaning Service, Driver, Staff, dan Supervisor memakai satu aplikasi. Menu mengikuti penugasan dan kewenangan. Server tetap memeriksa akses dan lingkup organisasi.
- Q34 — Sebelum shift, tampilkan jadwal, kesiapan dan tombol masuk. Selama shift, tampilkan progres, tugas berikutnya, sinkronisasi dan akses SOS bagi yang berwenang. Setelah pulang, ringkas jam, durasi, pekerjaan, bukti dan jadwal berikutnya.
- Q37 — Alur normal terdiri dari tekan absen, verifikasi wajah dan lokasi, lalu konfirmasi foto dan kirim. Otomatiskan pemeriksaan kesiapan. Target maksimal 15 detik dengan jaringan dan pencahayaan baik.
- Q38 — Tampilkan waktu setempat, lokasi, shift, status kehadiran, verifikasi, pengiriman, nomor dan akses bukti. Bedakan penyimpanan lokal, penerimaan server dan hasil pemeriksaan.
- Q69 — Uji Android lama RAM 2–3 GB, entry-level 3 GB, menengah 4–6 GB, tinggi 8 GB ke atas dan pembatas baterai agresif pada perangkat fisik yang mewakili pengguna. Konfirmasi dukungan Android 7 lewat pengujian.

## Uji dan kriteria penerimaan

- [ ] Uji dua shift, malam dan ruang habis pada RAM 3 GB. Dalam kondisi baik maksimal 15 detik. Bedakan tersimpan lokal dan diterima.
- [ ] Lampirkan hasil yang dapat diulang sesuai [matriks](../test-matrix.md) dan [kriteria bersama](../acceptance-criteria.md).

## Risiko dan pemulihan

Tolak penugasan di luar lingkup. Jika tampilan baru gagal pertahankan jalur lama yang sudah lolos uji.

Ikuti [prosedur perubahan](../implementation-plan.md) bila skema atau kontrak berubah.

## Bukti penyelesaian

Belum diverifikasi. Catat revisi, lingkungan, hasil aktual dibanding target, tautan artefak tersanitasi, risiko tersisa dan pemeriksa di [progres](../progress.md).

## Comments

Audit awal — Gunakan payload, otorisasi, dan kode kesalahan yang ada. Perubahan hanya pada penanganan lokal dan tampilan Android.

Catatan implementasi dan daftar uji fisik tersedia di [verifikasi 31](../verification-31.md). Target durasi dan perangkat Q69 menunggu verifikasi pengguna.
