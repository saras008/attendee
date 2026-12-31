# Kotak masuk Android · tiket 16

31 Desember 2026 · basis API 0bab090 dan Android 26d28ea dengan perubahan lokal. Pemeriksa Codex. [Prasyarat FCM](verification-22.md) dan [navigasi](verification-06.md). Pengujian lokal tanpa ponsel, jaringan eksternal aplikasi atau pengiriman Firebase.

## Perubahan

- Tombol lonceng membuka kotak masuk untuk pengguna sesi aktif. Tampilkan 50 pemberitahuan pribadi terbaru dan hingga 50 pemberitahuan komando sesuai hak akses. Pengelompokan Darurat, Kehadiran, Penugasan, Pekerjaan, Persetujuan dan Sistem memakai jenis yang diizinkan. API menambahkan category pada hasil pribadi tanpa membuka event mentah. Klien versi baru menempatkan pesan lama tanpa kategori di Sistem.
- Gabungkan berdasarkan pasangan sumber dan ID. Urutkan dengan waktu server, pertahankan berita tertunda, perbarui saat kembali ke aplikasi dan tampilkan gangguan sumber secara terpisah. Tampilan bergantung pada snapshot izin pengguna. Tidak ada penggabungan lintas sumber berdasarkan isi teks.
- Tujuan berasal dari daftar aplikasi. Periksa ulang izin pengguna dan konfigurasi melalui API sebelum navigasi. Jika izin berubah, tidak terhubung atau sesi berganti, hentikan navigasi. API tetap menegakkan hak baca dan keputusan cuti. Pemberitahuan darurat tidak memicu SOS otomatis. Peristiwa yang tidak memiliki tujuan aman tetap dapat dibaca tanpa tautan.
- Android 8 ke atas dapat membuka pengaturan kanal pengingat pulang dari ikon pengingat di kotak masuk. Perubahan berlaku untuk instalasi tersebut. Kanal SOS dan izin perusahaan tidak diubah. Android 7 memakai izin notifikasi tingkat aplikasi, tanpa kanal terpisah. Riwayat tetap dibaca dari server meski izin notifikasi sistem ditolak.

## Hasil pengujian

```sh
scripts/test-isolated.sh tests/test_mobile_push.py
cd mobile
flutter test --no-pub -r expanded test/features/guard_notifications
flutter analyze --no-pub lib/features/guard_notifications lib/app/shell/mobile_menu.dart test/features/guard_notifications
flutter build apk --debug --no-pub --dart-define=APP_ENV=staging --dart-define=API_BASE_URL=https://staging.example.test/api/v1 --dart-define=DEVICE_PROOFS_ENABLED=true
```

Flutter 6/6 lulus termasuk duplikasi ID, urutan terlambat, enam kategori, tujuan tak dikenal, kegagalan satu sumber, izin Android ditolak dan penolakan tautan oleh pemeriksa tiruan. Analisis sasaran bersih. API 1/1 lulus pada PostGIS sementara dengan dua peringatan deprekasi termasuk isolasi akun, respons tambahan dan FCM tiruan. APK debug staging sintetis dengan SDK FCM nonaktif berhasil dibangun dalam 60,1 detik dengan peringatan kompatibilitas plugin Kotlin.

## Batas penerimaan

Ulangi pada staging dengan dua akun uji lintas organisasi. Ubah kewenangan saat kotak masuk terbuka lalu coba buka tujuan lama. Periksa layar terkunci, pengingat pulang dan izin kanal, pengiriman ganda, pesan tertunda, pemulihan jaringan, logout serta tampilan sesudah masuk akun kedua. Pengiriman FCM sesungguhnya tetap menunggu kondisi tiket 22. Riwayat lebih lama dari jendela masing-masing endpoint belum memiliki paginasi gabungan. Hindari tangkapan layar berisi data pribadi.
