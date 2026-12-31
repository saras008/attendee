# Tiket 10 · Kendali pembaruan Android

31 Desember 2026 · Codex · backend 0bab090 dan mobile 26d28ea dengan perubahan lokal. Prasyarat [distribusi](verification-01.md), [revisi platform](verification-19.md) dan [pemulihan antrean](verification-37.md). Status berjalan, tanpa perubahan pada lingkungan produksi atau distribusi Play.

## Perilaku

Super Admin mengatur nilai di pengaturan mobile lingkup Platform. Simulasikan sebelum menerapkan. Alur mempertahankan verifikasi tambahan, tinjauan independen sesuai kebijakan dan audit versi. Tujuan pembaruan dibatasi ke Google Play untuk identitas paket lingkungan tersebut. Android membuka aplikasi Play Store yang terpasang dan mengarahkan pengguna ke admin jika tidak tersedia.

- Isikan nomor build terbaru dan persentase. Penempatan kelompok menggunakan hash ID akun di server, sehingga kenaikan dari 5 ke 20, 50 dan 100 persen mempertahankan anggota sebelumnya. Persentase adalah proporsi dari 100 kelompok, jumlah aktual pengguna dapat berbeda. Simulasi cakupan admin menghitung populasi potensial seluruh platform.
- Untuk pengguna dalam kelompok, build di bawah minimum wajib diperbarui, di bawah ambang saran memperoleh pengingat, dan di bawah build terbaru mendapat tawaran opsional. Batas itu sendiri termasuk versi yang memenuhi syarat. Versi teks lama tetap untuk kompatibilitas tampilan. Build tidak diketahui tidak pernah memenuhi batas wajib. Nanti menutup pengingat selama 24 jam selama tampilan tetap terpasang. Membuka ulang aplikasi dapat memunculkan pengingat lebih awal.
- GET /config/mobile menyertakan update. Kontrol hanya memblokir POST /attendance/sessions untuk check_in dengan HTTP 426. Sesi yang sudah diterbitkan, pemulihan bukti, antrean lama, check_out, SOS dan dukungan tidak ditutup oleh aturan ini. Jika koneksi putus, tidak ada pemeriksaan baru maupun penghapusan data. Pembatasan terbaru divalidasi server saat membuat sesi. UI mengambil konfigurasi kembali tiap lima menit dan ketika dimuat ulang.
- Migrasi aditif 0108_verified_build menyimpan build hasil verifikasi APK pada installation_keys. Hanya penilaian enforce yang lolos pemeriksaan bukti APK dapat memenuhi batas wajib. Metadata nama versi dan build biasa hanya untuk saran. Nilai null atau perangkat tanpa ikatan tidak dianggap lolos. Mengatur batas wajib memerlukan APK_SECURITY_MODE=enforce. Build minimum biasa juga mensyaratkan MOBILE_RECOVERY_VERIFIED_BUILD mencapai nomor tersebut. Bawaan nol. Jangan naikkan sebelum bukti pembaruan dari versi didukung dan pemulihan antrean lengkap. Minimum kritis melewati gerbang pemulihan, tetap berlaku saat Jeda dan tidak boleh diturunkan lewat pemulihan revisi.
- Bila indikator memburuk, pilih Jeda, simulasikan dan terapkan. Pulihkan nilai kompatibel dengan mempertahankan minimum kritis. Hentikan distribusi Play secara terpisah. Pengaturan ini mengendalikan rekomendasi dan operasi API, tidak mengubah konsol Play atau memberikan izin memperluas produksi.

## Uji lokal

```sh
scripts/test-isolated.sh tests/test_mobile_updates.py tests/test_apk_security.py tests/test_mobile_config.py
(cd frontend && npm test -- src/components/settings/mobile-settings.test.tsx)
(cd mobile && flutter test --no-pub -r expanded test/features/home test/core/error)
(cd mobile && flutter build apk --debug --no-pub --dart-define=APP_ENV=staging --dart-define=API_BASE_URL=https://staging.example.test/api/v1 --dart-define=DEVICE_PROOFS_ENABLED=true)
```

API dan PostGIS sementara lulus 27 tes dengan dua peringatan deprekasi. Pemeriksaan tambahan Jeda mempertahankan batas kritis. Ruff bersih pada modul kebijakan, migrasi dan tes baru. Alembic memiliki satu head. Latihan migrasi dan rollback tim sampai 0108 menghasilkan enam ID unik. Dua tes web lulus. Analisis Dart terfokus bersih. Flutter lulus 42 tes. APK debug staging sintetis berhasil dibangun dalam 134,5 detik dengan peringatan kompatibilitas plugin Kotlin. Tanpa instalasi atau distribusi.

## Belum terbukti

Belum ada pengujian lapangan pada APK terdahulu, Play internal, verifikasi atestasi perangkat nyata, kondisi tanpa jaringan setelah mulai ulang atau pemulihan bukti milik versi lama. Pemeriksa APK saat ini menolak split APK sehingga kompatibilitas distribusi AAB Play wajib diselesaikan dan diuji terpisah sebelum enforcement. Tahan semua aturan wajib dan perluasan sampai prasyarat tersedia.
