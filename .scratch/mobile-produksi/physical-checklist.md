# Lembar verifikasi Android fisik

Salin per perangkat. Catat tanggal, zona waktu, model, RAM, Android, versi dan nomor build, jaringan, penghemat baterai, pemeriksa. Isi setiap baris dengan lulus, gagal atau tertahan, waktu aktual dan ID uji tersamarkan. Kolom kosong berarti belum diuji.

Gunakan staging terisolasi dengan akun dan bukti sintetis. APK sintetis tiket 01 memakai alamat fiktif dan kunci sekali pakai sehingga tidak cocok untuk login atau pembaruan. Gunakan kandidat staging dengan URL aktif dan kunci tetap. Jangan hapus data aplikasi atau antrean. Jangan lampirkan swafoto, lokasi, nomor asli atau token. Untuk SOS koordinasikan dengan operator uji dan berhenti di dialer tanpa menelepon.

## Pemeriksaan utama

- [ ] 01 · Pada RAM 3 GB, instal dan perbarui APK bertanda tangan yang sama. Periksa login, versi dan antrean. Ulangi melalui jalur internal Play yang disetujui untuk AAB, terpisah bila sertifikat Play berbeda.
- [ ] 31 · Ukur dari tombol absen hingga respons terlihat, target maksimal tiga langkah dan 15 detik pada jaringan baik. Ikuti [skenario dua shift](verification-31.md).
- [ ] 05 · Tolak lalu pulihkan izin lokasi dan kamera. Pastikan tersedia panduan, percobaan ulang dan jalur alternatif tanpa mencatat sukses palsu.
- [ ] 05 · Shift 22.00–06.00 tanpa pulang, tutup aplikasi dari daftar terbaru. Catat jam notifikasi 05.45, 06.15 dan 07.00 pada hari berikutnya. Ulangi dengan hemat baterai dan setelah reboot lalu buka kunci. Catat keterlambatan. Hindari Force Stop. Ulangi dengan pulang 06.05 dan pastikan dua pengingat tersisa batal. Pulihkan pengaturan awal.
- [ ] 08 · Setelah 15 menit, akses terkunci. Uji biometrik lokal gagal dan berhasil, tangkapan layar sensitif dan pratinjau aplikasi.
- [ ] 29 · Tolak persetujuan biometrik dan gunakan alternatif yang tersedia. Catat bila server belum mengaktifkan verifikasi wajah.
- [ ] 13, 17 · Buka panduan pertama dan ulangi dari bantuan. Kirim laporan tanpa diagnostik lalu dengan persetujuan. Periksa riwayat dan balasan.
- [ ] 07 · Uji dengan antrean foto macet. Catat waktu terima server dan tampil operator secara terpisah, target tampil maksimal 5 detik. Uji juga Driver setelah aplikasi ditutup.

## Gelombang ketiga

Gunakan [protokol UAT](uat-33.md) untuk mencatat percobaan pada satu kandidat. Untuk pengujian 10 gunakan hanya konfigurasi staging terisolasi yang disiapkan operator. Jangan menerapkan kebijakan wajib pada produksi.

- [ ] 10 · Periksa tampilan versi terkini, opsional, disarankan dan wajib, termasuk saat Google Play tidak tersedia. Pada simulasi versi wajib pastikan hanya sesi masuk baru yang dibatasi, pulang, SOS uji dan antrean tetap tersedia. Verifikasi pemulihan antrean sebelum berpindah versi. Catat terpisah penerimaan APK universal dan split APK dari Play.
- [ ] 14 · Buka kalender pribadi bulan sebelumnya dan sekarang. Periksa dua shift pada tanggal yang sama, shift malam dan hari kosong. Cocokkan nomor bukti sebelum dan sesudah sinkronisasi. Buka klarifikasi dari masing-masing entri dan periksa ID yang dituju serta status peninjauan.
- [ ] 15 · Pada akun sintetis, ganti peran dan lokasi saat sesi aktif. Periksa aktivitas pribadi dan tim. Data lokasi lama tidak boleh terlihat setelah pergantian. Pastikan akses lama ditolak server. Uji tampilan ketika layanan terputus dan sesudah tersambung kembali.
- [ ] 33 · Catat durasi, bantuan, penghalang dan kode bukti anonim. Pertahankan hasil awal ketika mengulang. Periksa hasil bersama QA dan HR.

## Gelombang keempat

- [ ] 09 · Ikuti [profil kinerja](verification-09.md) selama 480 menit pada RAM 3 GB. Uji foto potret dan lanskap, keterbacaan watermark, latar belakang, pemulihan GPS dan ambang ruang 500/150 MB. Pastikan pembersihan cache tidak mengubah bukti atau antrean.
- [ ] 12 · Minta operator memeriksa [panel organisasi](verification-12.md) pada staging. Cocokkan versi serta laporan sinkronisasi dengan akun uji. Pastikan perangkat organisasi lain tidak terlihat dan sumber tanpa data tidak terbaca sebagai nol.
- [ ] 22 · Hanya pada staging Firebase yang diizinkan. Uji izin ditolak, rotasi token, pengulangan kirim, perangkat terkunci, aplikasi tertutup, logout dan pergantian akun. Pesan harus umum dan isi hanya terlihat setelah autentikasi akun yang berhak. Jangan mencatat token.
- [ ] 27 · Catat versi dan hash APK yang digunakan untuk UAT bersama QA. Ikuti [tinjauan rilis](verification-27.md) tanpa memakai APK sintetis.

## Gelombang kelima

- [ ] 16 · Buka kotak masuk setelah pesan terlambat dan ganda. Cabut izin tujuan pada server sebelum mengetuk pesan, lalu ganti akun. Pastikan data lama tidak terlihat dan tujuan terlarang tidak terbuka. Ubah pengingat pulang tanpa mengubah SOS.
- [ ] 18 · Ganti organisasi dan lokasi. Periksa nama, warna, logo rusak dan kontras pada tema perangkat. Pastikan nomor HR dan nomor operasional maupun darurat sesuai lingkup. Tutup dialer tanpa menelepon.
- [ ] 21 · Pada staging terisolasi, siapkan absensi tertunda. Putus jaringan, minta sinkronisasi ulang dari akun berwenang, lalu sambungkan perangkat. Periksa ID permintaan tetap sama selama menunggu, satu catatan di server dan laporan yang bebas koordinat, lampiran serta pesan kesalahan asli. Status percobaan bukan tanda penerimaan server.
- [ ] 38 · Uji skala hanya pada infrastruktur terisolasi oleh operator. Jangan gunakan ponsel pribadi sebagai target pembangkit beban.

## Gelombang keenam

- [ ] 39 · Ubah tema sistem saat aplikasi terbuka di jadwal, absensi, aktivitas dan profil. Periksa teks 200%, kontras tinggi dan warna organisasi saat shift malam. Setelah perubahan gelombang 8, periksa agar beranda layanan dan kamera mengikuti tema tanpa kilatan atau teks hilang.
- [ ] Catat build, model, versi sistem, hasil dan kendala tanpa data pribadi. Lampirkan hasil UAT pada build yang sama untuk [34](verification-34.md). Mulai observasi lapangan [04](verification-04.md) hanya setelah izin pilot disetujui.

## Gelombang kedelapan

- [ ] Periksa lima beranda dengan warna organisasi, ukuran teks 200% dan mode malam. Ulangi pergantian tema ketika kamera terbuka tanpa mengirim foto nyata.
- [ ] Ukur satu perjalanan GPS sintetis terkontrol dengan durasi dan kondisi pembanding yang sama. Pastikan indikator tampak selama perjalanan, pelacakan berhenti setelah selesai dan profil delapan jam terpisah. Lihat [panduan pengukuran](p1-wave8.md).
- [ ] Bandingkan satu kasus masuk dan pulang lintas tengah malam pada penugasan sama dengan dua transaksi berbeda. Cocokkan ID pada perangkat dan server tanpa menyalin bukti pribadi ke laporan.

## Pemulihan dan diagnostik

- [ ] T06 · Pada staging dengan akun sintetis, putuskan jaringan setelah server menerima transaksi. Buka ulang aplikasi dan pulihkan koneksi. Verifikasi satu catatan di server dan bukti lokal tetap ada sampai tanda terima yang sesuai. Bila gagal, jangan bersihkan data aplikasi. Catat waktu dan kode bukti.
- [ ] 32 · Hanya pada target instrumentasi staging yang disetujui dan telah dijadwalkan. Uji reboot, mode hemat baterai dan koneksi kembali. Cocokkan tanda terima jurnal di panel, bukan hanya status pekerjaan Android. Catat jendela yang terlewat. Pulihkan pengaturan perangkat setelah uji.
- [ ] 11 · Jangan mengaktifkan Crashlytics tanpa persetujuan privasi dan target QA khusus. Bila belum tersedia, tandai tertahan. Jangan mengirim log, pengenal perangkat atau data karyawan lewat lembar ini.

## Matriks lapangan

Untuk langkah yang memerlukan simulasi server, minta pendamping operator staging. Tandai tertahan bila prasyarat belum tersedia. Pemulihan server T20 dicatat terpisah di [matriks asal](test-matrix.md).

| ID | Tiket | Tindakan | Hasil wajib | Hasil dan waktu |
|---|---|---|---|---|
| T01 | 02 | Login pertama dengan instalasi sah | Sesi terikat instalasi dan lingkup yang benar |  |
| T02 | 02 | Login perangkat kedua tanpa persetujuan | Harus melalui pemindahan atau pemulihan |  |
| T03 | 20 | Laporkan HP hilang, coba refresh | Sesi perangkat ditangguhkan, web tak terkait tetap aktif |  |
| T04 | 03 | Putus koneksi sesudah foto dengan izin sah | Bukti lokal terenkripsi dan menunggu kirim |  |
| T05 | 03 | Tutup paksa dan buka ulang aplikasi | Antrean pemilik pulih dan dicoba lagi |  |
| T06 | 30 | Matikan HP sesudah server menerima sebelum respons sampai | Pengiriman ulang menghasilkan catatan yang sama |  |
| T07 | 30 | Tekan absen berulang dan kirim ulang ID dengan isi berbeda | Satu efek untuk isi sama, konflik isi berbeda tercatat |  |
| T08 | 31 | Masuk sebelum dan pulang setelah tengah malam | Satu penugasan sesuai zona waktu lokasi |  |
| T09 | 31 | Selesaikan dua shift satu tanggal | Dua catatan dengan ID penugasan berbeda |  |
| T10 | 05 | Berikan koordinat usang atau akurasi buruk | Panduan 30 detik dan aturan efektif tetap berlaku |  |
| T11 | 05 | Gagalkan tiga verifikasi wajah memakai simulasi | Jeda 60 detik, alternatif bantuan, tanpa pengesahan |  |
| T11a | 05 | Hentikan proses aplikasi setelah penjadwalan −15, +15 dan +60 menit, lalu simulasikan pulang | Satu notifikasi per slot, pembatalan menghapus notifikasi dan alarm tersisa. [Uji emulator](checkout-probe.sh) |  |
| T12 | 31 | Simulasikan ruang habis saat daring dan luring | Peringatan dan jalur daring bila tersedia, tanpa sukses palsu |  |
| T13 | 08 | Kedaluwarsakan token lalu gagalkan refresh | Login ulang tanpa kehilangan antrean |  |
| T14 | 03 | Putus layanan dengan dan tanpa izin luring | Mode terbatas, izin sah saja dan jalur darurat |  |
| T15 | 03 | Cabut instalasi saat luring lalu hubungkan | Akses normal ditolak, pemulihan terkendali |  |
| T16 | 37 | Perbarui aplikasi berisi antrean lama | Bukti dan ID terbaca pada versi baru |  |
| T17 | 08 | Logout lalu login pengguna berbeda | Arsip, antrean dan notifikasi tidak tertukar |  |
| T18 | 20 | Uji izin baca, ubah dan unduh lintas organisasi | Ditolak tanpa mengubah data atau membocorkan isi |  |
| T19 | 07 | Tekan SOS tanpa internet lalu sambungkan | Belum terkirim, alternatif telepon, satu laporan dan status operator akurat |  |
| R1 | 36 | Security memindai titik, melaporkan kegagalan dan serah terima | Progres rute benar dan aturan pulang diterapkan |  |
| R2 | 36 | Cleaning mengirim checklist dan foto saat jaringan putus | Bukti sesuai area pulih dan dapat diinspeksi |  |
| R3 | 36 | Driver memulai dan menutup perjalanan pada kendaraan berhenti | KM awal/akhir dan bukti terkait order berwenang |  |
| R4 | 36 | Staff memeriksa jadwal dan mengajukan izin | Pengajuan tunggal dan status pribadi terlihat |  |
| R5 | 36 | Supervisor beralih Saya/Tim Saya dan meninjau pengajuan | Hanya tim berwenang, tidak menyetujui pengajuan darurat sendiri |  |
| R6 | 20 | HR memulihkan perangkat dan merekonsiliasi gangguan | Alasan dan persetujuan dapat diaudit, tanpa duplikasi |  |
