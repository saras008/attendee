# Gelombang 9 · Privasi, biometrik dan diagnostik

1 Januari 2027 WIB · basis backend 86b6f0a dan mobile 26d28ea dengan perubahan lokal. Uji atas data sintetis. Tidak ada akses ke data nyata, produksi, SDK eksternal atau perangkat. Tanpa migrasi maupun perubahan kontrak API. **Tiket 11 dan 29 tetap parsial** sesuai metode audit gelombang 8.

## [11 · Diagnostik](issues/11-diagnostik.md)

- [Handler Dart](../../mobile/lib/core/error/crash_diagnostics.dart) hanya menerima satu pemasangan aktif per isolate. Laporan dibuat ulang dari daftar izin sebelum menunggu giliran. Maksimal 16 laporan tersanitasi termasuk yang sedang terkirim. Laporan tambahan selama antrean penuh dilewati. Hasil ini tidak dapat dipakai untuk menyimpulkan jumlah semua crash. Kegagalan redaksi atau transport dan pelepasan handler menghentikan panggilan yang masih menunggu. Panggilan yang sudah diserahkan ke SDK tidak bisa ditarik kembali.
- [Pemeriksa APK](../../mobile/scripts/release_pair.py) memakai apkanalyzer dari Android command-line tools untuk memeriksa manifest hasil penggabungan. [Pemeriksa AAB](../../mobile/scripts/VerifyBundle.java) membaca manifest modul dasar melalui protobuf Android. Keduanya meminta tepat satu metadata aplikasi firebase_crashlytics_collection_enabled dengan nilai false eksplisit. Atribut hilang, ganda atau referensi sumber daya ditolak.
- Empat tes gagal sebelum perbaikan pengiriman bersamaan dan pemasangan ganda. Setelah perubahan, 16 tes core/error dan analisis Dart terarah lulus, termasuk pembatasan antrean. [Uji APK](../../mobile/scripts/test_release_diagnostics.py) mencakup satu contoh sah dan tujuh konfigurasi negatif. Pemeriksaan ulang berpasangan pada artefak sintetis gelombang 7 di dist/mobile/ticket-01-synthetic-fm565kmg/verified berhasil, dengan peringatan JDK untuk pustaka Android. Sidik sertifikat dari metadata sintetis hanya memeriksa konsistensi lokal. Uji negatif XML dilakukan pada sisi APK. AAB diuji melalui pasangan lokal yang valid.
- Belum ada audit independen data otomatis, persetujuan SDK, uji crash di penyedia, validasi simbol, atau pemeriksaan pengaturan yang sudah tersimpan di perangkat. Pertahankan pengiriman nonaktif. Jika pemeriksaan gagal, tahan paket dan buat ulang setelah perbaikan. Jangan melewati pemeriksaan. Ikuti [ADR 0037](../../docs/adr/0037-diagnostik-mobile.md).

## [29 · Validasi wajah](issues/29-privasi.md)

[Evaluator](../../app/biometrics/evaluation.py) menerima rencana yang disimpan terpisah dan membandingkan setiap kelompok secara mandiri. Seluruh metrik FAR, FRR, APCER cetak, APCER layar dan BPCER diperiksa terhadap ukuran sampel minimum dan batas atas Wilson 95%. Kelompok dengan sampel besar tidak bisa menutupi kelompok kecil. Kasus pengambilan atau tinjauan yang belum selesai menahan hasil. Kelompok hilang, kode ganda, kolom asing atau hash konfigurasi yang berbeda ditolak. [Protokol](../../docs/mobile-privacy-validation.md) memuat skema dan arti kode keluar. Mode satu kelompok yang sudah ada tetap tersedia.

Suite awal gagal dimuat karena mode rencana belum tersedia. Setelah perubahan, 13 tes aritmetika, privasi input dan CLI lulus dengan satu peringatan deprekasi pytest-asyncio. Pemeriksaan hash hanya mencocokkan deklarasi. Evaluator tidak mengesahkan rilis. Belum ada dataset berizin, ambang yang disahkan, pengukuran wajah atau PAD independen, maupun bukti seluruh siklus penghapusan di lapangan. Fitur produksi tetap nonaktif.

## Reproduksi

```sh
.venv/bin/python -m pytest --noconftest -q tests/test_face_evaluation.py tests/test_face_plan.py
bash scripts/mobile-regression.sh unit
(cd mobile && flutter test --no-pub -r expanded test/core/error)
(cd mobile && dart analyze lib/core/error/crash_diagnostics.dart test/core/error/crash_diagnostics_test.dart)
(cd mobile && python3 scripts/release_pair.py recheck "$PAIR_DIR" "$STAGING_PIN")
```

Gunakan jalur absolut untuk pasangan staging dan sidik yang diperoleh independen pada kandidat resmi. Jalur unit lulus 73 tes Python utama, 5 alat profil, 4 konfigurasi rilis dan 1 pemeriksaan manifest. Tujuh tes rencana termasuk dalam unit dan tes evaluator, jangan dijumlahkan ganda.
