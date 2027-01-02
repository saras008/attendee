# Tiket 11 · perlindungan diagnostik Android

31 Desember 2026 · Codex · mobile 26d28ea dengan perubahan lokal · [Tiket](issues/11-diagnostik.md) · [ADR 0037](../../docs/adr/0037-diagnostik-mobile.md)

**Berjalan. Pengiriman eksternal tetap mati.** [25](verification-25.md) sudah diuji lokal. [29](verification-29.md) belum melengkapi peninjauan privasi. Belum ada persetujuan atas muatan otomatis, integrasi SDK Firebase di pubspec, proyek Firebase staging terverifikasi atau hasil crash di penyedia. Tidak ada kredensial, laporan eksternal, migrasi atau perubahan API. Pemeriksaan saat ini terbatas pada pemanggilan Dart dengan penampung tiruan dan manifest sumber.

## Yang sudah diuji

- [Startup](../../mobile/lib/main.dart) secara bawaan tanpa SDK maupun callback. Pemasangan hanya di staging dengan tinjauan eksplisit dan callback yang kompatibel dengan [recordError](https://pub.dev/documentation/firebase_crashlytics/latest/firebase_crashlytics/FirebaseCrashlytics/recordError.html). Status tinjauan harus ditetapkan saat integrasi oleh tim rilis setelah persetujuan. Parameter Dart itu sendiri tidak membuktikan adanya tinjauan.
- [Filter](../../mobile/lib/core/error/crash_diagnostics.dart) membangun laporan baru dari kategori tetap, modul dalam daftar izin atau app, penanda fatal, UUID v4 baru per kejadian dan satu frame sintetis. Pesan, objek asli, stack mentah, konteks Flutter, identitas, token, koordinat dan isi transaksi tidak diteruskan ke callback. Handler lokal sebelumnya tetap berjalan. Kegagalan pemrosesan atau callback menghentikan laporan berikutnya dalam instance itu. Frame sintetis tidak dapat memulihkan baris sumber asli.
- [Manifest](../../mobile/android/app/src/main/AndroidManifest.xml) mematikan pengumpulan Crashlytics otomatis secara bawaan. Verifikasi juga manifest gabungan dan pengaturan yang pernah disimpan di perangkat karena [pengaturan SDK Android](https://firebase.google.com/docs/reference/android/com/google/firebase/crashlytics/FirebaseCrashlytics) dapat mengesampingkan manifest.

Dari direktori mobile, tes awal gagal karena filter belum ada. Hasil akhir 11/11 lulus termasuk [enam tes diagnostik](../../mobile/test/core/error/crash_diagnostics_test.dart). Analisis tiga berkas tanpa temuan.

```sh
flutter test --no-pub test/core/error -r expanded
dart analyze lib/main.dart lib/core/error/crash_diagnostics.dart test/core/error/crash_diagnostics_test.dart
```

## Syarat uji staging

1. Pemilik privasi menilai data otomatis, pengenal instalasi dan sesi, laporan native dan ANR, penyimpanan lokal, tujuan transfer, akses, retensi dan penghapusan. Tolak bila ada data di luar ADR. Tinjau pula log handler bawaan secara terpisah. Filter Dart hanya mengontrol parameter callback.
2. Setelah disetujui, isolasi proyek dan SDK di build staging. Kunci versi dependensi dan pastikan tidak ada inisialisasi SDK di produksi. Pasang callback FirebaseCrashlytics.instance.recordError melalui startEmployeeApp. Verifikasi penonaktifan saat aplikasi baru, diperbarui, dimulai ulang dan luring. Periksa paket, versi, nomor build dan artefak simbol per build.
3. Uji sesi sintetis normal, exception Flutter tertangani, error platform tak tertangani dan crash native terpisah. Periksa laporan aktual per versi, modul, isi stack, data otomatis, simbol, klasifikasi fatal dan hitungan sesi. Pastikan tidak ada duplikasi. Bandingkan sesi tanpa crash dengan seluruh sesi terukur serta laporkan cakupan sesuai [32](verification-32.md). Sampel lokal ini tidak masuk indikator pilot.
4. Jika ada data terlarang, tahan rilis, hentikan pengiriman di SDK termasuk laporan tertunda, periksa ulang setelah restart, kembalikan build tanpa SDK dan minta pemilik privasi menindaklanjuti penghapusan. Jangan lampirkan muatan mentah ke tiket.

## Gelombang 12

[Adapter staging dan verifikasi simbol ELF](crash-wave12.md) memperbarui prosedur di atas. Gunakan parameter reporter dengan adapter StagingReporter pada startEmployeeApp. Callback recordError tidak lagi diterima langsung di startup. Tinjauan privasi, SDK dan pengujian vendor masih terbuka.
