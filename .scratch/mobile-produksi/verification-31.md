# Tiket 31 — penugasan, absensi dan bukti

Pemeriksa teknis Codex · basis mobile 26d28ea dengan perubahan lokal · [Tiket](issues/31-inti.md) · [Absensi 05](verification-05.md) · [Antrean 03](verification-03.md)

## Perubahan Android

- Riwayat mempertahankan nomor absensi per catatan serta nama shift dan lokasi dari server jika tersedia. Jam pulang tetap menyertakan tanggal lokal, termasuk saat melewati tengah malam.
- Setelah kirim, periksa waktu perangkat, shift, lokasi dan tanggal kerja jika ada kebijakan sesi. Nomor bukti berasal dari ID kejadian server atau ID absensi. Referensi lokal dipakai jika nomor server belum tersedia. Buka Bukti Saya melalui pemeriksaan kepemilikan dan kebijakan arsip yang sudah ada.
- Penerimaan server terpisah dari persetujuan, termasuk saat ditolak atau menunggu tinjauan. Status tersimpan di perangkat memerlukan entri antrean yang sesuai dengan jenis absensi dan ID transaksi dalam keadaan menunggu atau mengirim.
- Jika antrean tidak terbaca atau tidak ada entri yang sesuai, cek riwayat dan hubungi supervisor. Saat sistem berkas mengembalikan ENOSPC, bebaskan ruang tanpa menghapus data aplikasi dan cek riwayat sebelum mengulang. Percobaan ulang dalam sesi yang sama mempertahankan kunci transaksi.
- Kontrak API dan otorisasi tetap. Jadwal serta Beranda menggunakan jalur yang sudah ada. Uji riwayat memakai data sintetis dan tidak membuktikan pemilihan jadwal aktif oleh server.

## Pemeriksaan otomatis

Analisis Dart terfokus pada tiga berkas implementasi dan tiga berkas tes selesai tanpa temuan. Ulangi dari direktori mobile dengan perintah berikut.

```sh
flutter test --no-pub test/features/attendance/attendance_controller_test.dart test/features/attendance/attendance_flow_screen_test.dart test/features/attendance/attendance_history_screen_test.dart
```

Kasus baru meliputi dua shift satu hari dengan jam pulang esok hari, nomor bukti server dan akses arsip, serta simulasi ruang penuh, antrean kosong, antrean gagal dibaca dan transaksi tersimpan lokal. Hasil eksekusi mengikuti catatan suite terpadu di [progres](progress.md).

## Verifikasi fisik oleh pengguna — belum dijalankan

1. Gunakan akun uji berwenang dan dua shift sintetis, termasuk 22.00–06.00. Periksa kesesuaian Beranda dan Jadwal sebelum serta selama tiap shift, pastikan penugasan di luar lingkup tidak dapat diakses.
2. Pada perangkat RAM 3 GB, jaringan dan pencahayaan baik, ukur dari tekan absen sampai hasil server terlihat, termasuk verifikasi wajah, lokasi dan konfirmasi. Catat detik tiap percobaan masuk dan pulang, target maksimum 15 detik.
3. Periksa nomor, shift, tanggal kerja dan jam lokal pada kedua catatan. Setelah pulang periksa durasi, pekerjaan, bukti dan jadwal berikutnya. Periksa pergantian tanggal setelah shift malam.
4. Putuskan jaringan setelah sesi yang mengizinkan luring dibuat. Pastikan indikator penyimpanan lokal tanpa klaim penerimaan. Sambungkan lagi dan cocokkan satu transaksi di riwayat. Ulangi dengan kasus tinjauan serta penolakan server.
5. Dengan perangkat uji berkapasitas terbatas, periksa peringatan ruang rendah dan kegagalan tulis. Jangan hapus data aplikasi. Pastikan tidak ada bukti sukses palsu, lalu pulihkan ruang dan periksa riwayat sebelum mengulang.
6. Ulangi sesuai Q69 termasuk Android 7, RAM 2–3 GB, 4–6 GB, 8 GB ke atas dan penghemat baterai agresif. Catat versi aplikasi, perangkat, versi Android, waktu, status dan hasil tanpa foto wajah, koordinat, token atau nomor asli.
