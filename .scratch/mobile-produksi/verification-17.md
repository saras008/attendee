# Tiket 17 — panduan pertama dan bantuan

31 Desember 2026 · Pemeriksa teknis Codex · basis mobile 26d28ea dengan perubahan lokal · [Tiket](issues/17-panduan.md) · [Navigasi 06](verification-06.md)

## Alur untuk petugas

1. Setelah autentikasi, kenali Beranda, Jadwal, Absensi, Aktivitas dan Profil.
2. Baca tujuan penggunaan kamera, lokasi dan notifikasi. Panduan tidak meminta izin, mengambil foto, membaca koordinat atau merekam persetujuan biometrik.
3. Periksa status akun, penempatan, perangkat, kamera, lokasi dan GPS. Buka pengaturan Android jika diperlukan. Status izin dimuat ulang saat aplikasi kembali aktif atau saat petugas mengetuk Periksa ulang izin. Status perangkat berasal dari GET /devices/me dan dapat dimuat ulang secara terpisah.
4. Pelajari langkah masuk, pekerjaan sesuai layanan dan kewenangan, sinkronisasi serta pulang. Pilih Selesai untuk menutup panduan.

Aplikasi yang terhenti melanjutkan tahap yang belum selesai. Pilihan Lanjut nanti membuka Beranda dan menghentikan tampilan otomatis. Lanjutkan dari Profil → Bantuan → Panduan penggunaan. Setelah selesai, tautan yang sama memulai ulang materi tanpa menghapus catatan selesai. Laporkan Masalah dapat dibuka langsung dari panduan maupun Profil.

## Batas akses dan pemulihan

- Kemajuan di penyimpanan aman lokal dipisahkan berdasarkan organisasi dan pengguna. Kuncinya menggunakan hash pasangan ID. Isinya hanya indeks kemajuan dan penanda penundaan. Data ini tidak memberi hak akses dan tidak dikirim ke server.
- Akun lama tanpa catatan lokal juga akan melihat panduan saat pertama membuka Beranda setelah pembaruan. Tautan langsung ke tab lain tetap tersedia. Bila penyimpanan gagal dibaca, aplikasi membuka Beranda dan bantuan manual tetap tersedia. Bila penulisan gagal, kemajuan dapat hilang.
- Tidak ada migrasi, izin Android tambahan atau endpoint baru. Untuk mengembalikan versi lama, gunakan kembali AppShell langsung di AuthGate. Jangan ubah persetujuan privasi, ikatan perangkat atau data sesi.

## Verifikasi tanpa perangkat fisik

Jalankan dari direktori mobile.

```sh
flutter analyze --no-pub lib/features/profile lib/app/router/app_router.dart lib/features/auth/presentation/auth_gate.dart lib/features/home/presentation/dashboard_screen.dart test/features/home/app_shell_test.dart test/widget_test.dart test/features/profile
flutter test --no-pub --concurrency=2 --reporter expanded test/features/home test/widget_test.dart test/features/profile test/session_guard_test.dart test/features/attendance/gps_recovery_test.dart test/features/biometric/evidence_capture_screen_test.dart
flutter build apk --debug --no-pub --target-platform android-arm64 --dart-define=APP_ENV=staging --dart-define=API_BASE_URL=http://127.0.0.1:18080/api/v1
```

[Uji panduan dan navigasi](../../mobile/test/features/home/app_shell_test.dart) memakai penyimpanan sintetis kosong, status izin dan perangkat tiruan. Uji mencakup penundaan, pelanjutan, pemulihan setelah aplikasi terhenti, penolakan dan pengaktifan izin, penyelesaian, pengulangan dan isolasi antarorganisasi serta pengguna. Uji kembali dari pengaturan menemukan kesalahan pembaruan izin dan luapan tata letak jam Beranda. Keduanya diperbaiki.

Hasil akhir · 45 uji terfokus lulus dan analisis berkas terkait bersih. APK debug com.smartattendance.employee.staging versi 1.0.0+10 berhasil dibangun. aapt mengonfirmasi dukungan arm64-v8a, armeabi-v7a dan x86_64, apksigner mengonfirmasi v2 dan paket memuat materi panduan. SHA-256 fb62cbf81f51ac4fb9d1c1e09f736308b44717d2fad89db56b60c543ebd0dbf5. Gradle memperingatkan kompatibilitas plugin Kotlin dengan Flutter mendatang. Tidak ada pemasangan APK, interaksi izin Android nyata atau deployment. Penutupan formal menunggu tiket 06.
