# Tiket 22 · Jalur FCM untuk pemberitahuan Android

31 Desember 2026 · Codex · API 0bab090 dan Android 26d28ea dengan perubahan lokal. Status berjalan. [Prasyarat 25](verification-25.md) dan [08](verification-08.md). [ADR 0038](../../docs/adr/0038-notifikasi-android.md).

## Perilaku dan batas

- Migrasi 0109_mobile_push menambah pendaftaran per ikatan perangkat pribadi dan waktu percobaan berikutnya pada antrean PolicyNotice. POST /api/v1/devices/push menerima token saja dengan sesi mobile terikat, DELETE menghapus milik keluarga sesi aktif. Web dan sesi tak terikat tidak dapat mendaftar. Rotasi mengganti token terenkripsi dan logout server mencabut pendaftaran keluarga tersebut. Token yang sedang terikat ke instalasi berbeda ditolak 409 tanpa mengganti pemilik. API mengembalikan 503 jika kunci penyimpanan belum tersedia. Jangan mencatat token atau rahasia ke log dan tiket.
- Worker menggunakan [antrean pemberitahuan pribadi](../../app/attendance/services/policy_notices.py) yang sudah ada. Pengiriman FCM hanya untuk PolicyNotice, termasuk kebijakan dan sejumlah pemberitahuan operasional. Riwayat tetap di server. Jalur SOS tidak diubah. Tidak mencakup seluruh sumber notifikasi atau penggabungan kotak masuk tiket 16.
- [Worker HTTP v1](../../app/services/mobile_push.py) memeriksa ulang organisasi, pengguna, ikatan, keluarga sesi dan masa berlaku. Maksimal 50 pengiriman per putaran. Dorongan berlaku untuk peristiwa satu hari terakhir. Muatan layar hanya teks umum dan data berisi ID. FCM menerima tag yang sama untuk pengulangan dan TTL satu jam. Respons 200 dengan nama pesan menghapus status tertunda. UNREGISTERED menghapus pendaftaran. Kegagalan transport dicoba ulang setelah lima menit. Gangguan sesudah kirim sebelum commit dapat mengulang notifikasi. Pengiriman tidak membuktikan pengguna membacanya.
- [Android](../../mobile/lib/core/push/mobile_push.dart) merekonsiliasi token saat membuka shell terautentikasi dan kembali ke aplikasi. Bila izin mati, hapus pendaftaran. Kegagalan mengambil token tidak menghapus registrasi. Tidak membaca tujuan dari intent, hanya memuat ulang kotak masuk sesi aktif. Android menampilkan notifikasi sistem di latar belakang. Saat aplikasi terus di depan, perubahan token dan pesan baru menunggu pemuatan ulang atau resume. Logout luring tidak dapat segera mencabut registrasi server. Detail terlindungi login, teks umum mungkin masih muncul sebelum sesi berakhir.

## Pengoperasian staging oleh operator

Jalur bawaan mati. Gunakan proyek dan paket staging khusus. Aktifkan hanya setelah tinjauan privasi dan izin notifikasi. Siapkan sumber daya Android publik melalui STAGING_FCM_GOOGLE_APP_ID, STAGING_FCM_GOOGLE_API_KEY, STAGING_FCM_PROJECT_ID dan STAGING_FCM_GCM_DEFAULTSENDERID. Jangan gunakan kredensial server di APK. Gradle hanya menerima ENABLE_FCM=true pada staging dengan DEVICE_PROOFS_ENABLED=true, menggunakan firebase-messaging 24.1.2. Gunakan API staging HTTPS yang disetujui. Inisialisasi pengumpulan otomatis dimatikan. SDK aktif sudah dikompilasi dengan konfigurasi sintetis. Konfigurasi staging sesungguhnya belum digunakan.

Di backend sediakan FCM_PROJECT, FCM_TOKEN_KEY berupa kunci Fernet khusus dan FCM_ACCESS_TOKEN_FILE berupa jalur berkas akses OAuth singkat yang diperbarui operator. Beri hak minimum khusus pengiriman pada proyek staging. Saat FCM_PROJECT terisi, pengiriman lama melalui POLICY_PUSH_URL dilewati. Untuk menjeda, kosongkan jalur berkas akses sambil mempertahankan proyek dan mulai ulang worker. Jangan menghapus antrean dan jangan mengaktifkan jalur lama secara bersamaan. Untuk distribusi resmi, verifikasi pergantian akun, izin mati, rotasi token, status UNREGISTERED, layar terkunci, logout saat luring, notifikasi saat aplikasi ditutup dan hilangnya jaringan dengan akun sintetis. Hindari tangkapan layar data pribadi.

## Pemeriksaan lokal

```sh
scripts/test-isolated.sh tests/test_mobile_push.py tests/test_policy_workflow.py::test_archive_and_expiry_reminder_once
(cd mobile && flutter analyze --no-pub lib/core/push test/core/push lib/app/shell/app_shell.dart)
(cd mobile && flutter test --no-pub -r expanded test/core/push)
(cd mobile && flutter build apk --debug --no-pub --dart-define=APP_ENV=staging --dart-define=API_BASE_URL=https://staging.example.test/api/v1 --dart-define=DEVICE_PROOFS_ENABLED=true)
```

Dua tes Flutter lulus, analisis tiga sasaran bersih. APK debug staging sintetis dengan SDK nonaktif berhasil dikompilasi dalam 38,5 detik. Ada peringatan kompatibilitas Kotlin pada plugin lama. Tidak ada pengiriman eksternal, login nyata, publikasi atau akses ponsel.

PostGIS sementara lulus dua tes dalam 49,71 detik dengan dua peringatan deprekasi. FCM tiruan menguji rotasi token, enkripsi, kegagalan 503 dan penundaan, pengiriman ulang dengan ID sama, isolasi riwayat, penghapusan dan logout. Tes lain menjaga jalur lama. Pengulangan tes FCM setelah pengetatan konflik token lulus dalam 29,34 detik. Konflik token antarinstalasi yang masih aktif perlu diuji khusus. Pendaftaran kedaluwarsa tidak menerima pesan, namun pembersihan fisik pendaftaran yang tidak melewati logout masih memerlukan kebijakan retensi. Ruff bersih pada empat berkas Python baru.


## Verifikasi tambahan SDK aktif

Build debug staging ENABLE_FCM=true dengan nilai fiktif awalnya ditolak karena pembuatan resValue dinonaktifkan. Mengaktifkan buildFeatures.resValues hanya saat FCM diaktifkan memperbaikinya. Build ulang lulus dalam 90,2 detik. Pemeriksaan aapt pada APK mengonfirmasi paket com.smartattendance.employee.staging, FirebaseMessagingService tidak diekspor, firebase_messaging_auto_init_enabled dan firebase_data_collection_default_enabled bernilai false. Kedua varian kini dicakup oleh langkah kompilasi CI. APK terakhir memakai sumber daya Firebase fiktif, jangan gunakan untuk pengujian kirim. Pengiriman nyata, penerimaan di latar depan, retensi token kedaluwarsa dan pengujian perangkat masih terbuka.
