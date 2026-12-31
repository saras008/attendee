# Tiket 06 — navigasi petugas

31 Desember 2026 · Pemeriksa teknis Codex · basis mobile 26d28ea dengan perubahan lokal. [Tiket](issues/06-navigasi.md) · [Prasyarat 31](issues/31-inti.md) · [Peta dependensi](dependency-map.md)

## Perilaku yang diperiksa

| Menu | Hasil |
|---|---|
| Beranda | Identitas organisasi dan lokasi dari sesi. Untuk layanan umum, tindakan utama mengikuti sesi aktif, hasil pulang atau jadwal libur. Driver memakai alur tugas yang sudah tersedia. |
| Jadwal | Jadwal hari kerja dan tanggal berikutnya dari endpoint shift pribadi. Shift yang berakhir setelah tengah malam diberi keterangan. Data esok dibaca berdasarkan tanggal kerja server tanpa menimpa cache hari ini. |
| Absensi | Masuk sesuai izin, pulang, riwayat bukti dan sinkronisasi. Menutup akses masuk tidak menutup pulang atau pengiriman ulang. |
| Aktivitas | Patroli dan tamu untuk Security, checklist dan laporan untuk Cleaning, order untuk Driver. Staff mempunyai cuti, pengumuman dan sinkronisasi. Pemantauan, persetujuan dan BKO mengikuti peran masing-masing. |
| Profil | Pengajuan cuti dan izin, bantuan tiket 13, informasi akun dan kontrol perangkat yang tersedia. |

Tautan lama tasks, reports, review, leave dan settings diteruskan ke tujuan yang sesuai. Kembali dari tab selain Beranda membuka Beranda. Tautan yang tidak diizinkan menampilkan petunjuk pemulihan. Pengaturan GET /config/mobile dipisahkan menurut pengguna dan organisasi serta dimuat ulang setiap lima menit saat provider aktif. Jika pengaturan belum tersedia, menu mengandalkan snapshot sesi dan menampilkan tindakan coba lagi saat terjadi kesalahan. Server tetap memeriksa operasi. Tidak ada perubahan skema atau endpoint.

## Uji otomatis yang dapat diulang

Jalankan dari mobile dengan dependensi tiket 25 yang sudah disiapkan.

```sh
flutter test --no-pub --reporter expanded
flutter test --no-pub --reporter expanded test/features/home test/features/attendance/attendance_history_screen_test.dart test/widget_test.dart
flutter analyze --no-pub lib/app lib/features/home lib/features/attendance/presentation/attendance_history_screen.dart lib/features/driver/presentation/driver_dashboard.dart lib/features/attendance/presentation/attendance_screen.dart lib/features/profile test/features/home
flutter build apk --debug --no-pub --target-platform android-arm64 --dart-define=APP_ENV=staging --dart-define=API_BASE_URL=http://127.0.0.1:18080/api/v1
```

- 229 tes Flutter lulus. Setelah penambahan asersi tombol pulang dan bukti, 27 tes terfokus lulus. Rangkaian ini tumpang tindih.
- [Tes navigasi](../../mobile/test/features/home/app_shell_test.dart) meliputi lima peran, tab aktif, kembali, tautan lama, layanan yang dinonaktifkan, pencabutan akses saat halaman tim terbuka, pembaruan shift pagi menjadi malam, teks 200% pada 360 × 800 dan perubahan tema. [Tes beranda](../../mobile/test/features/home/dashboard_screen_test.dart) memeriksa fase kerja dengan data sintetis.
- Analisis berkas terkait bersih. Analisis seluruh proyek juga menemukan lima temuan di luar perubahan tiket ini pada unggah media, sumber kamera dan modul Cleaning.
- Mode gelap mengikuti sistem untuk navigasi, Jadwal dan Aktivitas. Konten layar lama masih memakai tema terang. Pengujian tidak membuktikan waktu absensi 15 detik, kinerja RAM 3 GB atau kompatibilitas perangkat fisik. Tiket 31 masih terbuka sehingga penutupan formal ditunda. Tidak ada deployment.
- APK debug staging ARM64 com.smartattendance.employee.staging versi 1.0.0+10 berhasil dibangun dan diverifikasi dengan apksigner v2. SHA-256 59638bc324f2a37ad7c3c32a49abc13b7b341c83dca32e9f8e5e8bb3b1927cc8. Gradle memperingatkan kompatibilitas plugin Kotlin pada versi Flutter mendatang.
