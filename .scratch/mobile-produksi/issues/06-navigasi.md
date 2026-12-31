# Sesuaikan navigasi dan pesan pemulihan dengan tugas

Status: needs-triage

P1 · Fase 4 · Penanggung jawab usulan — Android

Prasyarat langsung — [31](31-inti.md)

## Tujuan dan kondisi awal

Ikuti butir 15–16 dalam [spesifikasi](../spec.md). Uji alur sesuai kewenangan pengguna dan lokasi.

Tab Driver berbeda dan Peta Area dapat berujung halaman tidak tersedia. Periksa kembali pada revisi yang dikerjakan.

Rujukan — [mobile/lib/app/shell/app_shell.dart](../../../mobile/lib/app/shell/app_shell.dart), [mobile/lib/features/home/presentation/dashboard_screen.dart](../../../mobile/lib/features/home/presentation/dashboard_screen.dart)

## Ruang lingkup dan kontrak

Satukan lima tujuan. Pilih tindakan utama menurut fase shift, izin efektif dan data terakhir. Sediakan pesan pemulihan Indonesia. Tidak termasuk perluasan produksi tanpa keputusan 35.

Tidak mengusulkan endpoint baru dalam tiket ini.

## Aturan dari [spesifikasi](../spec.md)

- Q1 — Security, Cleaning Service, Driver, Staff, dan Supervisor memakai satu aplikasi. Menu mengikuti penugasan dan kewenangan. Server tetap memeriksa akses dan lingkup organisasi.
- Q15 — Gunakan Beranda, Jadwal, Absensi, Aktivitas dan Profil. Sesuaikan aktivitas dengan kewenangan termasuk tugas layanan, izin, cuti, pemantauan tim, persetujuan dan BKO. Beri akses langsung SOS dari beranda bagi yang berwenang.
- Q16 — Tampilkan pesan Bahasa Indonesia dan tindakan pemulihan yang relevan tanpa memaparkan kesalahan teknis mentah.
- Q33 — Gunakan identitas organisasi, latar terang, mode gelap, teks mengikuti ukuran sistem, tombol besar, ikon berlabel, animasi ringan dan tata letak satu tangan. Sertakan teks dan ikon untuk setiap warna status.
- Q34 — Sebelum shift, tampilkan jadwal, kesiapan dan tombol masuk. Selama shift, tampilkan progres, tugas berikutnya, sinkronisasi dan akses SOS bagi yang berwenang. Setelah pulang, ringkas jam, durasi, pekerjaan, bukti dan jadwal berikutnya.
- Q35 — Terapkan lima menu Q15 untuk semua personel termasuk Driver dan Supervisor. Letakkan fitur pekerjaan di Aktivitas dengan pintasan beranda. Sediakan pengajuan, bantuan dan pengaturan di Profil.
- Q36 — Sembunyikan fitur tanpa kewenangan atau belum diaktifkan organisasi. Jelaskan hambatan sementara. Hindari halaman kosong. Server memeriksa setiap permintaan.

## Uji dan kriteria penerimaan

- [x] Uji lima peran, perubahan shift, tombol kembali, tautan langsung, teks besar dan pencabutan izin. Tab aktif harus sesuai isi.
- [x] Lampirkan hasil yang dapat diulang sesuai [matriks](../test-matrix.md) dan [kriteria bersama](../acceptance-criteria.md).

## Risiko dan pemulihan

Jangan tampilkan data peran lama. Pertahankan rute lama sebagai pengalihan berizin.

Ikuti [prosedur perubahan](../implementation-plan.md) bila skema atau kontrak berubah.

## Bukti penyelesaian

[Hasil otomatis dan batas cakupan](../verification-06.md). Penutupan formal menunggu tiket 31.

## Comments

Q33–36 menetapkan desain aksesibel, beranda dinamis dan lima menu konsisten termasuk Driver dan Supervisor. Uji tab aktif dan fitur tersembunyi.

Kontrak sebelum implementasi · Gunakan GET /config/mobile tiket 19 dan jadwal aktif yang sudah tersedia, tanpa perubahan API. Lima tab home/schedule/attendance/activity/profile. Tautan tasks, reports, leave, review, settings dipetakan ke tab baru atau subhalaman sesuai kewenangan. Penolakan UI tidak menggantikan pemeriksaan server. Pertahankan akses pulang dan sinkronisasi bila masuk dinonaktifkan.
