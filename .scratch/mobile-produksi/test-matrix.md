# Matriks uji penerimaan

Status awal semua skenario adalah belum dijalankan. Gunakan akun sintetis milik dua organisasi, dua lokasi, penugasan malam dan dua shift terpisah. Catat versi, prasyarat, tindakan, hasil aktual dan bukti per ID. Jalankan skenario kritis pada kandidat yang sama di staging terisolasi.

| ID | Tiket | Tindakan | Hasil wajib |
|---|---|---|---|
| T01 | 02 | Login pertama dengan instalasi sah | Sesi terikat instalasi dan lingkup yang benar |
| T02 | 02 | Login perangkat kedua tanpa persetujuan | Harus melalui pemindahan atau pemulihan |
| T03 | 20 | Laporkan HP hilang, coba refresh | Sesi perangkat ditangguhkan, web tak terkait tetap aktif |
| T04 | 03 | Putus koneksi sesudah foto dengan izin sah | Bukti lokal terenkripsi dan menunggu kirim |
| T05 | 03 | Tutup paksa dan buka ulang aplikasi | Antrean pemilik pulih dan dicoba lagi |
| T06 | 30 | Matikan HP sesudah server menerima sebelum respons sampai | Pengiriman ulang menghasilkan catatan yang sama |
| T07 | 30 | Tekan absen berulang dan kirim ulang ID dengan isi berbeda | Satu efek untuk isi sama, konflik isi berbeda tercatat |
| T08 | 31 | Masuk sebelum dan pulang setelah tengah malam | Satu penugasan sesuai zona waktu lokasi |
| T09 | 31 | Selesaikan dua shift satu tanggal | Dua catatan dengan ID penugasan berbeda |
| T10 | 05 | Berikan koordinat usang atau akurasi buruk | Panduan 30 detik dan aturan efektif tetap berlaku |
| T11 | 05 | Gagalkan tiga verifikasi wajah memakai simulasi | Jeda 60 detik, alternatif bantuan, tanpa pengesahan |
| T11a | 05 | Hentikan proses aplikasi setelah penjadwalan −15, +15 dan +60 menit, lalu simulasikan pulang | Satu notifikasi per slot, pembatalan menghapus notifikasi dan alarm tersisa. [Uji emulator](checkout-probe.sh) |
| T12 | 31 | Simulasikan ruang habis saat daring dan luring | Peringatan dan jalur daring bila tersedia, tanpa sukses palsu |
| T13 | 08 | Kedaluwarsakan token lalu gagalkan refresh | Login ulang tanpa kehilangan antrean |
| T14 | 03 | Putus layanan dengan dan tanpa izin luring | Mode terbatas, izin sah saja dan jalur darurat |
| T15 | 03 | Cabut instalasi saat luring lalu hubungkan | Akses normal ditolak, pemulihan terkendali |
| T16 | 37 | Perbarui aplikasi berisi antrean lama | Bukti dan ID terbaca pada versi baru |
| T17 | 08 | Logout lalu login pengguna berbeda | Arsip, antrean dan notifikasi tidak tertukar |
| T18 | 20 | Uji izin baca, ubah dan unduh lintas organisasi | Ditolak tanpa mengubah data atau membocorkan isi |
| T19 | 07 | Tekan SOS tanpa internet lalu sambungkan | Belum terkirim, alternatif telepon, satu laporan dan status operator akurat |
| T20 | 26 | Pulihkan database terpisah sebelum pengiriman terakhir | Bukti dan audit cocok, target RPO/RTO terpenuhi |
| R1 | 36 | Security memindai titik, melaporkan kegagalan dan serah terima | Progres rute benar dan aturan pulang diterapkan |
| R2 | 36 | Cleaning mengirim checklist dan foto saat jaringan putus | Bukti sesuai area pulih dan dapat diinspeksi |
| R3 | 36 | Driver memulai dan menutup perjalanan pada kendaraan berhenti | KM awal/akhir dan bukti terkait order berwenang |
| R4 | 36 | Staff memeriksa jadwal dan mengajukan izin | Pengajuan tunggal dan status pribadi terlihat |
| R5 | 36 | Supervisor beralih Saya/Tim Saya dan meninjau pengajuan | Hanya tim berwenang, tidak menyetujui pengajuan darurat sendiri |
| R6 | 20 | HR memulihkan perangkat dan merekonsiliasi gangguan | Alasan dan persetujuan dapat diaudit, tanpa duplikasi |

## Cakupan perangkat dan kondisi

- Uji fisik Android lama 2–3 GB untuk kompatibilitas, 3 GB sebagai kelas utama minimum, 4–6 GB, 8 GB ke atas dan perangkat dengan penghemat baterai agresif. Pilih merek dari inventaris pilot. Rekam OS dan build tanpa nomor seri. Catat keputusan dukungan Android 7.
- Ulangi T04–T07, T13–T16 dan T19 pada RAM 3 GB dan mode hemat baterai. Uji izin kamera/lokasi ditolak, jaringan lambat, mode pesawat, pergantian jaringan, latar belakang serta izin luring kedaluwarsa. Uji pemulihan setelah reboot secara fisik.
- UAT staging melibatkan 3 Security, 3 Cleaning, 2 Driver, 2 Staff, 2 Supervisor dan 2 HR/Admin. Berikan skenario sebelum memberikan panduan. Catat pertolongan dan kegagalan. Validasi biometrik sesungguhnya melalui prosedur terpisah Q73. Simulasi tidak membuktikan akurasi.
- Uji beban terisolasi dalam 10 menit per tingkat dengan 50/50, 1.000/300, 5.000/1.500 dan 10.000/3.000 akun/transaksi. Ukur latensi, penggunaan CPU/RAM, antrean dan pencocokan ID sebelum meningkatkan beban.

## Verifikasi per lapisan

Ikuti [CI](../../.github/workflows/ci.yml). Jalankan flutter analyze, flutter test terfokus, tes widget dan integrasi perangkat. Uji backend pada PostGIS sekali pakai yang diverifikasi sebelum menjalankan fixture. Mulai dari tests/test_device_proofs.py, tests/test_device_sessions.py, tests/test_attendance_continuity.py dan tests/test_database_backups.py sesuai tiket. Uji tipe, alur admin dan pembatasan peran di web. Tinjau kontrak klien lama/baru dan migrasi sebelum promosi.
