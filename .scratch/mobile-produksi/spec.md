# Kesiapan produksi aplikasi mobile

Putaran 1–6 disetujui. Persyaratan berikut masih perlu diuji.

1. Security, Cleaning Service, Driver, Staff, dan Supervisor memakai satu aplikasi. Menu mengikuti penugasan dan kewenangan. Server tetap memeriksa akses dan lingkup organisasi.
2. Prioritaskan Android termasuk perangkat RAM 3 GB. Evaluasi iOS setelah Android stabil.
3. Siapkan AAB untuk Google Play Store dan APK bertanda tangan untuk pengujian internal.
4. Dukung kehadiran sesuai izin luring, patroli, checklist, dan bukti pekerjaan dengan sinkronisasi otomatis. Tampilkan dengan jelas ketika SOS belum terkirim.
5. Pertahankan satu perangkat pribadi terdaftar per akun, verifikasi wajah, GPS, penggantian terkendali, pemulihan akses perangkat, dan kehadiran darurat sesuai ADR 0007–0012. Mode kios mengikuti ADR 0011.
6. Uji selama 14 hari di 1–2 lokasi dengan sekitar 20–50 petugas, termasuk shift malam dan jaringan buruk. Bedakan durasi pilot dari masa transisi pendaftaran dalam ADR 0012.
7. Tuntaskan keandalan login, absensi, sinkronisasi, pemulihan perangkat, dan pemantauan produksi sebelum menambah modul bisnis.

## Putaran 2 — Operasi lapangan

8. Perbarui posisi selama 30 detik. Tampilkan akurasi, jarak, panduan, dan bantuan supervisor. Terapkan kebijakan efektif di server.
9. Pandu pencahayaan dan posisi wajah. Setelah tiga kegagalan, jeda 60 detik. Jika berulang, tawarkan bantuan supervisor dan pengajuan pembaruan wajah melalui HR. Kegagalan saja tidak mengunci akun permanen.
10. Jika kebijakan mengizinkan, sediakan Ajukan Kehadiran Tanpa Jadwal dengan verifikasi wajah, GPS, lokasi berwenang, alasan dan persetujuan sebelum disahkan.
11. Ingatkan 15 menit sebelum akhir shift serta 15 dan 60 menit sesudahnya jika belum pulang. Ikuti batas kebijakan untuk Belum check-out. Koreksi memerlukan alasan dan bukti. Jangan membuat jam pulang otomatis.
12. Enkripsi antrean persisten. Cegah duplikasi saat kirim ulang. Pisahkan status pengiriman dan pemeriksaan sesuai ADR 0025. Tampilkan Menunggu Sinkronisasi, Mengirim data, Menunggu pemeriksaan, Kehadiran tercatat, atau Perlu tindakan sesuai tahap. Saat batas pengiriman habis, arahkan ke supervisor untuk validasi manual.
13. Siapkan izin luring sebelum shift ketika daring jika diizinkan dan tampilkan kesiapan di beranda. Tanpa izin sah, gunakan kehadiran darurat dengan verifikasi supervisor dan persetujuan independen sesuai ADR 0010.
14. Pulihkan bukti absensi, foto kebersihan, draf checklist, patroli, bukti driver dan pengajuan tertunda setelah aplikasi ditutup atau HP mati. Pisahkan per pengguna dan organisasi. Lanjutkan saat sistem mengizinkan atau aplikasi dibuka.
15. Gunakan Beranda, Jadwal, Absensi, Aktivitas dan Profil. Sesuaikan aktivitas dengan kewenangan termasuk tugas layanan, izin, cuti, pemantauan tim, persetujuan dan BKO. Beri akses langsung SOS dari beranda bagi yang berwenang.
16. Tampilkan pesan Bahasa Indonesia dan tindakan pemulihan yang relevan tanpa memaparkan kesalahan teknis mentah.
17. Bedakan SOS Belum terkirim, Terkirim, Diterima petugas dan Ditangani. Sediakan tombol telepon ke nomor operasional darurat lokasi yang diatur perusahaan.

## Q18 — Syarat perluasan pilot

Selama pilot pada butir 6, uji HP RAM 3 GB, shift malam, GPS buruk, pergantian perangkat dan koneksi terputus.

- Sesi bebas crash ≥99,5% dan keberhasilan pengiriman absensi valid ≥99%.
- Nol bukti pekerjaan hilang, transaksi ganda, akses lintas organisasi tanpa izin, dan bug kritis terbuka.
- P95 beranda siap digunakan ≤3 detik pada kondisi normal.
- P95 sinkronisasi ≤60 detik setelah jaringan pulih dengan aplikasi aktif.

## Putaran 3 — Kesiapan teknis

19. Terapkan Play Integrity bertahap sesuai ADR 0008. Izinkan opsi pengembang, tinjau indikasi root, evaluasi perangkat lama, tolak GPS palsu sesuai kebijakan. Setelah evaluasi, blokir operasi sensitif pada aplikasi terbukti dimodifikasi dan blokir emulator tanpa izin. Server memutuskan akses.
20. Login awal dengan kredensial dan verifikasi perangkat. Simpan token penyegaran dengan aman sesuai masa sesi server. Setelah 15 menit tidak aktif minta biometrik atau PIN perangkat. Autentikasi ulang tindakan sensitif. Cabut sesi perangkat hilang segera dan pertahankan antrean terenkripsi saat sesi berakhir.
21. Enkripsi data sensitif, samarkan pratinjau aplikasi dan batasi tangkapan layar biometrik serta identitas sensitif. Hindari token, koordinat dan data wajah di log. Ikuti ADR 0025 untuk arsip pribadi tanpa penyimpanan otomatis ke galeri.
22. Gunakan GPS untuk verifikasi absensi, bukti kebersihan, patroli sesuai kebijakan, perjalanan aktif jika wajib dan SOS sesuai izin. Matikan secara bawaan di luar kerja. Pelacakan berkelanjutan perlu tujuan jelas, indikator aktif dan persetujuan.
23. Uji HP RAM 3 GB. Target P95 beranda ≤3 detik, kamera ≤2 detik, kompresi ≤3 detik. Target RAM normal ≤250 MB, unduhan per perangkat ≤50 MB dan tambahan konsumsi baterai ≤5 poin persentase selama 8 jam penggunaan ringan tanpa GPS terus-menerus.
24. Target rata-rata 250–500 KB per foto jika kualitas memungkinkan. Ikuti ADR 0025, jaga keterbacaan watermark dan kualitas verifikasi wajah. Tampilkan estimasi ukuran antrean. Jangan menunggu Wi-Fi untuk SOS atau absensi mendesak.
25. Saat aktif, coba kirim segera ketika jaringan pulih. Periksa seluruh antrean saat dibuka dan gunakan penjadwalan Android di latar belakang. Prioritaskan SOS, absensi, bukti mendekati kedaluwarsa, patroli dan perjalanan, lalu kebersihan dan lainnya. Laporkan hasil per antrean dan pisahkan kegagalan.
26. Saat server terganggu, tampilkan pemberitahuan dan waktu pembaruan jadwal tersimpan. Ikuti izin luring untuk absensi, kewenangan tersimpan untuk checklist, kebijakan patroli, autentikasi lokal Bukti Saya dan jalur SOS Q17. Persetujuan, pergantian perangkat dan perubahan sensitif menunggu koneksi.
27. Peringatkan saat ruang tersisa <500 MB dan tandai kritis jika <150 MB. Tampilkan pemakaian per kegiatan dan bersihkan cache aman. Lindungi bukti tertunda. Tawarkan pengiriman daring langsung dengan peringatan jika arsip gagal tersimpan. Jangan klaim berhasil tanpa penyimpanan atau penerimaan server.
28. Server menentukan versi terkini, opsional, disarankan dengan pengingat berkala, atau wajib untuk operasi yang tidak kompatibel. Uji pemulihan antrean dan bukti lama sebelum mewajibkan versi. Pembatasan keamanan kritis dapat berlaku segera.
29. Uji internal lalu pilot tertutup, kemudian perluas 5%, 20%, 50%, 100%. Hentikan perluasan bila crash meningkat, bukti hilang atau ada masalah autentikasi dan absensi. Sediakan penonaktifan fitur dari server dengan kontrol keamanan tetap berlaku.
30. Gunakan Firebase Crashlytics setelah pemeriksaan privasi sesuai ADR 0037.
31. Tambahkan Monitoring Aplikasi Mobile di web untuk Super Admin dan admin organisasi sesuai lingkup server. Tampilkan perangkat aktif, adopsi versi, sesi bebas crash, keberhasilan absensi, antrean tertunda, kegagalan sinkronisasi, masalah per lokasi dan waktu laporan terakhir.
32. Sediakan Laporkan Masalah dengan nomor tiket, kategori, keterangan, waktu, versi, status dan tanggapan. Petugas dapat meninjau diagnostik opsional sebelum mengirim. Jangan sertakan data sensitif otomatis.

## Putaran 4 — Pengalaman petugas

33. Gunakan identitas organisasi, latar terang, mode gelap, teks mengikuti ukuran sistem, tombol besar, ikon berlabel, animasi ringan dan tata letak satu tangan. Sertakan teks dan ikon untuk setiap warna status.
34. Sebelum shift, tampilkan jadwal, kesiapan dan tombol masuk. Selama shift, tampilkan progres, tugas berikutnya, sinkronisasi dan akses SOS bagi yang berwenang. Setelah pulang, ringkas jam, durasi, pekerjaan, bukti dan jadwal berikutnya.
35. Terapkan lima menu Q15 untuk semua personel termasuk Driver dan Supervisor. Letakkan fitur pekerjaan di Aktivitas dengan pintasan beranda. Sediakan pengajuan, bantuan dan pengaturan di Profil.
36. Sembunyikan fitur tanpa kewenangan atau belum diaktifkan organisasi. Jelaskan hambatan sementara. Hindari halaman kosong. Server memeriksa setiap permintaan.
37. Alur normal terdiri dari tekan absen, verifikasi wajah dan lokasi, lalu konfirmasi foto dan kirim. Otomatiskan pemeriksaan kesiapan. Target maksimal 15 detik dengan jaringan dan pencahayaan baik.
38. Tampilkan waktu setempat, lokasi, shift, status kehadiran, verifikasi, pengiriman, nomor dan akses bukti. Bedakan penyimpanan lokal, penerimaan server dan hasil pemeriksaan.
39. Sediakan kalender dan daftar pribadi dengan rincian, status, bukti dan pengajuan koreksi per penugasan termasuk beberapa shift pada satu tanggal. Ikuti ADR 0006 dan keputusan server untuk Alpa.
40. Security melihat progres patroli, titik berikutnya, pemindaian, titik terlewat, waktu berikutnya dan alasan gagal pindai. Sediakan rute, tamu, serah terima, kejadian, riwayat dan SOS.
41. Kelompokkan tugas kebersihan per area dengan progres, instruksi, checklist, bukti sebelum dan sesudah sesuai aturan, kendala, inspeksi dan pengerjaan ulang. Sediakan temuan dan pencatatan material.
42. Utamakan perjalanan aktif dan order berikutnya. Sediakan riwayat, pemeriksaan kendaraan dan pelaporan kendala sesuai jenis penempatan. Minimalkan interaksi saat bergerak dan isi detail ketika berhenti aman.
43. Staff melihat absensi, jadwal, riwayat, saldo cuti, izin, koreksi, pengumuman, profil dan bantuan sesuai kebutuhan.
44. Pisahkan Saya dan Tim Saya untuk Supervisor. Ringkasan server mencakup kebutuhan, kehadiran, izin, persetujuan, inspeksi, pengganti dan kejadian dalam lingkup tugas.
45. Satukan notifikasi darurat, kehadiran, penugasan, pekerjaan, persetujuan dan sistem. Periksa kewenangan saat membuka tujuan. Pengguna mengatur pengingat biasa. Ikuti kebijakan perusahaan dan izin sistem untuk keamanan dan darurat.
46. Panduan awal maksimal empat tahap meliputi fungsi, izin dan privasi, kesiapan akun dan perangkat, serta absensi dan pekerjaan. Minta izin saat diperlukan. Panduan dapat dibuka kembali melalui bantuan.
47. Satukan status antrean dengan jumlah, ukuran, progres, alasan gagal, waktu percobaan terakhir, coba lagi dan sinkronisasi manual. Pisahkan pemeriksaan dari pengiriman dan cegah penghapusan tidak sengaja.
48. Gunakan satu aplikasi dengan logo, nama, warna tervalidasi kontras, kontak HR, bantuan operasional, nomor darurat per lokasi dan pengumuman organisasi. Pertahankan navigasi dan standar keamanan bersama.

Contoh tampilan, nama, angka dan isi kartu dalam wawancara merupakan ilustrasi. Fitur tambahan tetap mengikuti prioritas Q7.

## Putaran 5 — Backend, administrasi dan infrastruktur

49. Satukan ringkasan, pengaturan, perangkat, versi, kesehatan, sinkronisasi, notifikasi, laporan masalah dan riwayat perubahan di menu web Aplikasi Mobile. Gunakan kembali layanan dan halaman yang ada.
50. Server membatasi fitur menurut batas platform, aktivasi organisasi, layanan, lokasi, kewenangan dan keadaan operasional. Cakup absensi, patroli, kebersihan, Driver, tamu, cuti, SOS, pengumuman dan koreksi. Aktivasi tidak melonggarkan keamanan.
51. Tampilkan sumber nilai dari platform, organisasi, lokasi atau layanan dan penugasan sesuai jenis pengaturan. Versi minimum milik platform, branding milik organisasi, nomor darurat milik lokasi. Ikuti ADR 0014 untuk absensi.
52. Sebelum penerapan, tampilkan perubahan dan dampaknya pada petugas, lokasi dan penugasan. Simpan versi, alasan, waktu aktivasi dan riwayat. Periksa kewenangan saat memulihkan versi sebelumnya.
53. Tampilkan petugas, lokasi, model HP, Android, versi aplikasi, status perangkat, kontak dan sinkronisasi terakhir, risiko dan tanggal registrasi. Jangan kumpulkan IMEI, nomor seri atau MAC.
54. Tangguhkan perangkat hilang, verifikasi identitas, tinjau permintaan melalui HR, setujui dan aktifkan pengganti lalu kirim pemberitahuan keamanan. Tampilkan alasan, status, riwayat, bukti dan tindakan sesuai izin. Ikuti ADR 0009–0010 termasuk batas pemindahan mandiri sekali dalam 30 hari.
55. Super Admin mengelola platform dan versi minimum. Super Admin serta admin organisasi mengelola fitur, branding, pemantauan dan laporan dalam lingkupnya. HR mengelola kebijakan absensi dan pemulihan. Admin organisasi dan supervisor dapat melihat kebijakan sesuai lingkup. Supervisor dapat mengajukan pemulihan. Pemulihan oleh admin lain serta penanganan laporan oleh HR dan supervisor memerlukan izin khusus. Batasi monitoring HR dan supervisor. Server memeriksa lingkup, autentikasi tambahan dan audit tindakan sensitif.
56. Tampilkan SOS dalam lima detik sesuai ADR 0029, perbarui masalah kritis tiap 30 detik, statistik operasional tiap lima menit dan tren secara berkala. Tampilkan waktu laporan terakhir.
57. Peringatan kritis untuk layanan absensi mati, indikasi akses lintas organisasi tanpa izin, bukti hilang terkonfirmasi atau kegagalan teknis >5% dari minimal 20 transaksi dalam 10 menit. Prioritas tinggi untuk antrean dilaporkan tertunda >1 jam, penyimpanan server >80% dan sertifikat mendekati kedaluwarsa. Versi lama bersifat informasi. Pisahkan penolakan bisnis dan gabungkan peringatan sejenis.
58. Batasi pemantauan antrean pada jumlah, jenis, usia tertua, percobaan terakhir, kategori kesalahan, kontak terakhir dan penyelesaian. Admin boleh meminta percobaan ulang saat terhubung tanpa menghapus antrean atau mengesahkan penerimaan.
59. Gunakan FCM sesuai ADR 0038.
60. Hubungkan laporan masalah ke pusat bantuan internal. Catat kategori, prioritas, penanggung jawab, komunikasi dan waktu penyelesaian. Status meliputi Baru, Ditugaskan, Diproses, Menunggu petugas, Selesai dan Dibuka kembali. Pisahkan dari koreksi dan SOS.
61. Uji dengan data sintetis untuk 50/50, 1.000/300, 5.000/1.500 dan 10.000/3.000 pengguna terdaftar/transaksi absensi dalam 10 menit. Sertakan foto, wajah, GPS dan sinkronisasi serentak setelah gangguan. Ini sasaran uji.
62. Pertahankan FastAPI, PostgreSQL/PostGIS dan Redis. API menangani login, otorisasi, lokasi dan jadwal. Ukur kapasitas proses wajah khusus. Pisahkan bertahap pekerjaan notifikasi, laporan besar, foto nonkritis, rekap dan pembersihan terjadwal berdasarkan beban. Tunggu semua validasi wajib sebelum keputusan kehadiran.
63. Pisahkan development, staging dan production termasuk database, foto, kredensial, Firebase dan API. Bedakan identitas visual serta package ID staging.
64. Target RPO database ≤15 menit dan RTO layanan utama ≤2 jam. Cadangkan database penuh harian, lindungi perubahan sesuai RPO dan cadangkan foto otomatis sesuai retensi. Uji pemulihan terisolasi setiap bulan dan setelah perubahan besar sesuai ADR 0027–0028. Pertahankan syarat nol kehilangan bukti Q18.
65. Terapkan CI/CD bertahap dengan lint, analisis, uji unit dan integrasi, pemeriksaan migrasi, build backend/web/mobile, staging, UAT, persetujuan, produksi, pemantauan dan rollback. Jaga kompatibilitas versi yang didukung, data dan antrean lama.

## Putaran 6 — Implementasi dan peluncuran

66. P0 wajib sebelum pilot, P1 sebelum peluncuran massal dan P2 untuk penyempurnaan. Lihat [roadmap](roadmap.md) untuk batas tiap tahap.
67. Jalankan delapan fase dengan hasil terukur dan dependensi sesuai [peta pekerjaan](dependency-map.md).
68. Pertahankan Flutter, FastAPI, PostgreSQL/PostGIS, Redis, Next.js dan penyimpanan saat ini. Refaktor bertahap berdasarkan pengukuran.
69. Uji Android lama RAM 2–3 GB, entry-level 3 GB, menengah 4–6 GB, tinggi 8 GB ke atas dan pembatas baterai agresif pada perangkat fisik yang mewakili pengguna. Konfirmasi dukungan Android 7 lewat pengujian.
70. Wajib lulus 20 skenario kritis dan alur tiap peran pada [matriks uji](test-matrix.md).
71. Otomatiskan analisis, tes Flutter, backend, web, integrasi, kontrak, migrasi, keamanan dan pengukuran performa sesuai perubahan. Gunakan data sintetis dan database sekali pakai untuk fixture destruktif.
72. UAT staging melibatkan 3 Security, 3 Cleaning, 2 Driver, 2 Staff, 2 Supervisor dan 2 HR/Admin. Seluruh tugas kritis berhasil, ≥95% tugas rutin mandiri dan tanpa kendala penghalang pekerjaan utama.
73. Pertahankan pembatasan biometrik produksi hingga persetujuan, retensi, penghapusan, penahanan sah, validasi wajah, keaktifan dan alternatif operasional terbukti sesuai [panduan produksi](../../docs/PRODUCTION_HARDENING.md).
74. Lindungi transaksi yang sudah dikonfirmasi sesuai [ADR 0039](../../docs/adr/0039-penerimaan-bukti-mobile.md). Uji rekonsiliasi independen dan perketat pemulihan bila perlu.
75. Terapkan klasifikasi SEV-1 hingga SEV-4 dan waktu respons di [register risiko](risk-register.md). Tidak boleh ada SEV-1/2 terbuka saat peluncuran massal.
76. Pilot hari 1–3 sebanyak 5–10 petugas, hari 4–7 sebanyak 15–25 dan hari 8–14 sebanyak 20–50 di 1–2 lokasi. Hentikan perluasan saat insiden kritis.
77. Supervisor mencatat gangguan dan bukti, pihak independen menyetujui kehadiran darurat, HR merekonsiliasi sebelum dampak penggajian. Cegah duplikasi dan audit pengecualian.
78. Kumpulkan persetujuan Engineering, QA, Infrastruktur, Keamanan dan privasi, HR, Operasional serta keputusan akhir pemilik produk dengan bukti.
79. Gunakan tiket Markdown lokal dengan tujuan, kondisi, batas, dependensi, aturan, kontrak, penerimaan, pengujian, risiko, migrasi, pemulihan dan bukti.
80. Baca konteks dan ADR, audit implementasi, perbarui tiket, tetapkan penerimaan, uji perilaku baru lalu implementasikan, verifikasi regresi dan keamanan, dokumentasikan hasil. Pertahankan kompatibilitas.
81. Jadikan [indeks implementasi](implementation-plan.md) dan dokumen terkait acuan bersama sebelum coding.
