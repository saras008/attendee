# Tema lapangan dan kajian awal iOS

31 Desember 2026 · basis 0bab090 dan mobile 26d28ea dengan perubahan lokal · Codex · Flutter 3.50.1 di macOS. Prasyarat [09](issues/09-performa.md) dan [18](verification-18.md) masih menunggu bukti lapangan.

## Cakupan dan hasil

Navigasi, jadwal, tab absensi, aktivitas dan profil mengikuti kecerahan sistem. Warna organisasi yang telah divalidasi MobileBrand menjadi dasar palet Material, dengan pasangan warna teks dan latar serta dukungan kontras tinggi. Tanpa warna organisasi pada mode terang normal, tema lama tetap digunakan. Beranda khusus layanan dan rute di luar shell seperti kamera tetap menggunakan tema terang. Alur dan izin pilot tetap sama.

Jalankan dari mobile dengan dependensi yang sudah tersedia.

```sh
flutter analyze --no-pub lib/app/theme/app_theme.dart lib/app/shell/app_shell.dart lib/features/profile/presentation/profile_screen.dart lib/features/attendance/presentation/attendance_screen.dart test/features/home/app_shell_test.dart test/core/identity/field_theme_test.dart
flutter test --no-pub -r expanded test/features/home/app_shell_test.dart test/core/identity/mobile_brand_test.dart test/features/attendance/attendance_break_test.dart test/core/identity/field_theme_test.dart
```

Analisis enam berkas bersih. Seluruh 22 tes lulus. Pada simulasi 360 × 800 dan teks 200%, pergantian jadwal pagi ke malam, pembukaan absensi dan profil serta kembali ke terang berjalan tanpa galat Flutter. Pengujian awal menemukan kegagalan interpolasi gaya teks saat tema berganti. Shell kini membangun ulang isi tab saat berganti keluarga tema. Lima pasangan warna pada sampel organisasi #91213C mencapai rasio minimal 4,5 dalam mode terang dan gelap dengan kontras normal dan tinggi.

UAT tersisa pada Android RAM 3 GB di kondisi redup. Periksa logo, keterbacaan peringatan antrean, tombol istirahat dan keluar, posisi gulir sesudah pergantian tema, serta kenyamanan transisi ke beranda dan kamera terang. Catat model, versi, skala teks dan hasil tanpa identitas pekerja. Bila terjadi regresi kembalikan pemilihan tema shell sebelumnya. Warna organisasi dapat dikosongkan lewat konfigurasi 19.

## Kelayakan iOS

Keputusan awal adalah menunda porting sampai hasil Android 09 dan 18 diterima dan kebutuhan pengguna iPhone terukur. Logika Dart dan klien API dapat digunakan kembali. Belum ada direktori mobile/ios dan plugin mobile/packages/installation hanya mendeklarasikan Android.

| Bidang | Kebutuhan sebelum persetujuan |
| --- | --- |
| Keamanan | Rancang penyimpanan kunci Keychain, penguncian lokal dan bukti integritas instalasi yang dapat diverifikasi server. Uji pencabutan, penggantian akun dan perlindungan tampilan sensitif tanpa menurunkan kebijakan Android. |
| Operasi | Petakan kanal Android untuk pengingat pulang, sinkronisasi latar, pemeriksaan ruang penyimpanan, notifikasi dan panggilan darurat. Uji izin kamera, GPS, APNs, mode hemat daya, reboot, shift malam dan pemulihan offline pada iPhone fisik kelas minimum dan terkini. |
| Distribusi | Tentukan pemilik akun organisasi, Mac dan Xcode untuk CI, pengenal aplikasi tiap lingkungan, sertifikat, profil, akses TestFlight, jalur distribusi akhir dan peninjauan privasi. |
| Biaya | Anggaran tahun pertama mencakup perangkat uji, Mac atau sewa CI, keanggotaan pengembang, hari kerja rekayasa dan QA dikalikan tarif tim serta dukungan tahunan. Minta penawaran lokal dan estimasi tim sebelum memutuskan. |

Belum ada build, pengeluaran, distribusi atau perubahan kebijakan iOS. Produk dan keamanan perlu meninjau ulang kelayakan setelah Android stabil.
