# Gelombang 11 · Audit 14 tiket parsial dan ekspor indikator

Dasar penilaian mengikuti [audit gelombang 10](audit-wave10.md). Kolom kode menjelaskan cakupan lokal beserta kekurangan yang teridentifikasi. Kolom bukti tetap menjadi syarat terpisah. Hasil sintetis tidak memberi izin pilot.

| Tiket | Kode dan batas implementasi | Bukti eksternal yang diperlukan |
|---|---|---|
| [04](verification-04.md) | Rekonsiliasi lintas malam tersedia. Masukan JSON dengan kunci berulang ditolak | Izin 34 lalu pilot 14 hari serta rekonsiliasi HR dan payroll |
| [09](verification-09.md) | Foto ditahan selama pemeriksaan penyimpanan dan saat akun berubah. Optimasi lanjutan mengikuti hasil pengukuran | RAM 3 GB, GPS, kamera, baterai dan data pada perangkat |
| [11](verification-11.md) | Antrean tersanitasi tersedia. Masih perlu integrasi SDK, callback dan simbol setelah persetujuan privasi | Persetujuan 29 dan validasi laporan pada staging |
| [21](verification-21.md) | Panel dapat memakai ekspor otomatis 32. Ambang lintas kantor diperbaiki. Retry tetap memakai izin server | Sumber aktual 32 dan latihan petugas |
| [24](verification-24.md) | HTTP dua proses dan Redis lulus lokal | Stabilitas berulang dengan inferensi aktual, Redis dan jaringan terukur |
| [26](verification-26.md) | Simulasi pemulihan lokal tersedia | Host terpisah dengan akses kunci independen dan pengukuran RPO/RTO |
| [29](verification-29.md) | Kontrol privasi dan pemeriksaan statistik tersedia. Perubahan ambang mengikuti kalibrasi | Kalibrasi dan validasi independen tiap kelompok |
| [32](verification-32.md) | Penggabungan dan ekspor otomatis tersedia. Produsen riwayat lengkap percobaan, observasi server dan agregasi diagnostik nyata masih perlu dihubungkan | Akses sumber resmi, cakupan pengamatan dan latihan piket |
| [33](verification-33.md) | Kontrak dan pemeriksa hasil tersedia | UAT 14 peserta pada kandidat resmi |
| [34](verification-34.md) | Pemeriksa izin tersedia | Bukti prasyarat dan persetujuan tujuh fungsi |
| [35](verification-35.md) | Pemeriksa tahap tersedia | Pilot 04, kapasitas 38 dan keputusan tiap tahap |
| [36](verification-36.md) | API dan widget lima peran diuji. Supervisor mengikuti izin per rekaman | Alur lengkap pada kandidat staging yang sama |
| [37](verification-37.md) | Simulasi pergantian API mencakup SOS tertunda. Cakupan kompatibilitas alur lain perlu dibuktikan | Dua APK dengan kunci sama, upgrade dan rollback dengan antrean serta rekonsiliasi payroll |
| [38](verification-38.md) | HTTP dua proses sampai 1.000 akun tersedia. Selidiki selisih kinerja dan perluas alat setelah ambang terpenuhi. Uji tingkat lebih tinggi dan titik jenuh tetap diperlukan | Kapasitas terukur pada infrastruktur representatif |

## Prosedur 21 dan 32

Jalankan [penerbit](../../scripts/pilot_feed.py) pada Python 3.12 Linux/macOS dengan dua direktori privat terpisah yang sudah tersedia. Gunakan akun layanan yang dapat menulis keluaran dan memberi API akses baca dengan UID yang sama. Tetapkan cakupan secara eksplisit sesuai daftar kantor dan build yang disetujui. Ulangi opsi cohort untuk setiap pasangan.

```sh
python -m scripts.pilot_feed --organization "$ORG" --cohort "$SITE/$BUILD" \
  --source "$PRIVATE_DIR" --output "$MOBILE_PILOT_EXPORT_DIR" --watch
```

Untuk setiap jendela, produsen tepercaya mengganti dua berkas secara atomik dengan organisasi, start, end dan pasangan site/build yang sama persis. Gunakan waktu UTC, UUID dan nomor build positif. Batasi tiap berkas termasuk hasil ke 4 MiB.

- `<org>.server.json` mengikuti [Export](../../app/services/pilot_metrics.py). Isi submissions dengan daftar kosong dan penghitung sesi dengan nol. Hilangkan client dan diagnostics dari reported.
- `<org>.client.json` mengikuti [ClientWindow](../../app/services/pilot_feed.py). Tetapkan source ke attempt_history. Setiap cohort membawa site, build, reported_at, submissions lengkap termasuk penolakan bisnis dan waktu eligible_sync bila berlaku. Sertakan diagnostics hanya jika tersedia dengan reported_at, sessions, measured dan crashed_sessions. Gunakan alias transaksi yang konsisten. Jangan menyertakan identitas, log mentah atau token. Laporan antrean tersisa saja tidak cukup untuk penyebut.
- Contoh input sintetis tersedia di [tes penerbit](../../tests/test_pilot_feed.py). Produsen bertanggung jawab atas otorisasi, kelengkapan dan pemetaan alias. CLI tidak mengautentikasi perangkat atau mengambil data langsung dari basis data.

Mode watch memeriksa setiap 10 detik dan mencatat perubahan status serta pemulihan tanpa rincian kesalahan mentah. Tanpa watch, kode keluar 2 menunjukkan kegagalan dan 0 menunjukkan publikasi berhasil atau identik. Periksa metrics_hold dan stale_sources terpisah. Data kritis kedaluwarsa setelah 30 detik dan sumber lain setelah lima menit. Hasil lama tidak diperbarui saat input gagal. Pantau check_sources serta umur data di panel. Hasil `<org>.json` diterbitkan secara atomik dengan kunci direktori dan izin 0600. Jendela mundur atau isi berbeda untuk akhir jendela yang sama ditolak. Tidak ada perubahan deployment, pemasangan SDK atau pengiriman keluar.

## Bukti lokal

Kasus dua lokasi masing-masing satu kegagalan teknis dari sepuluh transaksi awalnya gagal menghasilkan peringatan. [Panel](../../app/services/mobile_health.py) kini menambahkan satu kelompok lintas lokasi bila seluruh lokasi dikenali dan sinyal tersebut belum muncul di tingkat kantor. Ambang tepat 5% tetap tidak memicu peringatan teknis.

27 tes lulus dengan lingkungan pengujian terisolasi tanpa koneksi DB atau Redis. Jalankan `python -m unittest tests.test_pilot_feed tests.test_pilot_metrics tests.test_pilot_staging scripts.test_pilot_feed`. [Tes watch](../../scripts/test_pilot_feed.py) mencakup deduplikasi, kedaluwarsa, kegagalan dan pemulihan. Ruff lulus pada lima berkas Python terkait. Belum ada validasi sumber lapangan.
