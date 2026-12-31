# Tiket 13 — laporan Android milik petugas

31 Desember 2026 · Codex · basis mobile 26d28ea dan API 0bab090 dengan perubahan lokal. [Tiket](issues/13-bantuan.md) · [Kontrak pusat bantuan](verification-23.md)

## Alur dan privasi

Buka Profil → Laporkan Masalah. Pilih kategori, tulis pesan dan kirim. Riwayat di bawah formulir menampilkan laporan sendiri per 50 tiket. Buka untuk melihat nomor, versi aplikasi saat melapor, waktu lokal, status dan percakapan. Petugas bisa membalas dan membuka kembali tiket selesai dengan alasan. Untuk keadaan darurat dan koreksi gunakan jalur khusus masing-masing.

Versi paket Android dikirim di app_version bila tersedia. Diagnostik dimatikan secara bawaan. Tinjau diagnostik opsional menampilkan tingkat API Android dan mode build. Sertakan menambahkan teks itu ke pesan sehingga terlihat oleh penanggung jawab dan tersimpan bersama percakapan. Batal atau Hapus diagnostik tidak menambahkan teks. Batas pesan termasuk diagnostik 2.000 karakter. Tidak ada unggahan otomatis foto, GPS, log atau identitas perangkat.

Klien menggunakan sesi aktif dan endpoint pelapor tiket 23. Ketukan ganda dibatasi selama permintaan berlangsung. Saat respons hilang, periksa riwayat lalu coba ulang tanpa mengedit pesan. ID permintaan dan draf bertahan saat detail dibuka dan ditutup di layar yang sama. Data tidak disimpan permanen atau diantrekan. Setelah keluar dari layar atau aplikasi ditutup, periksa riwayat sebelum mengirim lagi. Konflik revisi meminta pemuatan ulang. Jika layanan gagal, petugas diarahkan ke supervisor atau HR setempat. SUPPORT_CONTACT dapat diatur saat build untuk kontak bantuan umum.

## Verifikasi tanpa perangkat

Jalankan dari akar repositori.

```sh
(cd mobile && flutter analyze --no-pub lib/features/profile lib/app/router/app_router.dart test/features/profile)
(cd mobile && flutter test --no-pub --reporter expanded test/features/profile test/features/home test/session_guard_test.dart test/widget_test.dart test/features/field_repositories_test.dart)
scripts/test-isolated.sh tests/test_support.py tests/test_api_contract.py
(cd mobile && flutter build apk --debug --no-pub --target-platform android-arm64 --dart-define=APP_ENV=staging --dart-define=API_BASE_URL=http://127.0.0.1:18080/api/v1)
```

- Analisis bersih. 33 tes Flutter lulus termasuk 9 tes bantuan. Dio dan kanal Android disimulasikan. Respons tertunda menghasilkan satu POST dan nomor baru ditampilkan setelah konfirmasi. Pengulangan setelah gangguan menggunakan ID sama, termasuk setelah memeriksa riwayat. Pratinjau, pembatalan, penghapusan, batas pesan, balasan dan pembukaan kembali lulus.
- Enam uji API lulus pada PostGIS sementara dengan dua peringatan deprekasi pustaka. Server mengembalikan nomor yang sama untuk pengulangan, menolak akses pengguna lain dan menjaga isolasi organisasi.
- Build staging debug ARM64 berhasil. aapt memeriksa com.smartattendance.employee.staging 1.0.0+10, apksigner memverifikasi tanda tangan v2. SHA-256 cde3d7f34b103e4c70447314b5c304938153fc432cd0228430e434bf383b48e4. Ada peringatan kompatibilitas Kotlin Gradle Plugin untuk versi Flutter mendatang.
- Pasang API tiket 23 beserta migrasi 0105 sebelum klien. Jika perlu, hentikan penulisan sesuai prosedur tiket 23 sambil mempertahankan akses baca. Tidak ada migrasi tambahan, deployment, atau uji perangkat fisik. Pengujian widget dan server terpisah. Penutupan formal menunggu tiket 23.
