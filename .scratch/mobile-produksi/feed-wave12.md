# Tiket 32 · Sumber pemantauan lokal

**Keputusan tetap tertahan.** Satu percobaan gagal dan pengiriman ulang yang diterima menghasilkan alias transaksi yang sama pada Flutter dan Python. Integrasi PostGIS menguji pembacaan transaksi dan publikasi panel pada data sintetis. Verifikasi tidak menggunakan aplikasi di ponsel, jaringan publik, kredensial produksi, SDK atau data pegawai nyata.

## Cara kerja

1. Runner staging memakai [PilotAttempts.collect](../../mobile/lib/features/attendance/data/pilot_attempts.dart) dengan ApiClient terikat, UUID v4 acak yang berbeda per peserta per jendela dan fungsi yang menunggu seluruh pengajuan serta retry. Proses menyimpan waktu dan hasil tiap percobaan hanya di memori selama eksekusi yang diamati. Batas 10.000 per eksekusi. Perubahan sesi saat selesai, klien lain dan operasi yang masih berjalan menggagalkan ekspor. Tanpa runner, aplikasi tidak mengaktifkan pencatatan. [Tes perangkat lunak](../../mobile/test/features/attendance/attendance_repository_test.dart) menjalankan repository, antrean dan pengiriman batch dengan transport uji.
2. Susun hasil dengan [pilotClientJson](../../mobile/tool/pilot_history.dart) untuk satu organisasi dan jendela selesai. Gunakan waktu penutupan pengamatan sebagai end. Masukkan waktu jaringan kembali hanya jika diukur independen untuk transaksi yang layak. Formatter menghasilkan teks JSON tanpa menulis atau mengirimnya. Operator tepercaya menyediakan tiga berkas di direktori privat tersendiri. Nama berkas diawali UUID organisasi.
3. **.client.json** mengikuti ClientWindow dengan source attempt_history dan tanpa diagnostics. **.server.json** mengikuti [Export](../../app/services/pilot_metrics.py) untuk pengukuran lain, dengan submissions dan receipts kosong, tiga hitungan sesi nol dan tanpa reported.server, reported.client, reported.diagnostics. **.private.json** mengikuti [Observations](../../app/services/pilot_sources.py). Isinya organisasi, start, end, peserta dengan penempatan/site, build dan namespace yang disahkan, checks per UUID kejadian dari audit pemulihan dan bukti independen, serta diagnostics per partisi agregat unik yang tidak tumpang tindih. Gunakan daftar kosong bila diagnostik tidak tersedia. Jangan menyalin berkas privat ke direktori panel. Tidak ada ID sesi diagnostik atau rincian crash.
4. Jalankan [pekerja](../../scripts/pilot_feed.py) dari akar repo dengan akun PostgreSQL baca terbatas dan direktori sumber yang hanya bisa ditulis operator. Opsi database hanya menerima APP_ENV staging atau test. Ulangi opsi cohort untuk seluruh cakupan yang diotorisasi. Direktori keluaran dipakai oleh MOBILE_PILOT_EXPORT_DIR.

```sh
.venv/bin/python -m scripts.pilot_feed --database --organization "$ORG" \
  --cohort "$SITE/$BUILD" --source "$PRIVATE" --output "$REPORTS"
```

Pekerja memeriksa penempatan dalam organisasi, seluruh kejadian masuk dan pulang peserta pada jendela tersebut serta organisasi, pegawai dan kantor pada catatan terkait. Penolakan bisnis harus cocok dengan catatan server. Rekonsiliasi memakai UUID pengganti dan membedakan aksi masuk dan pulang. Pemulihan tidak diasumsikan berhasil. Hasil audit yang hilang menolak publikasi. Agregat sesi memakai waktu pengukuran tertua dan menolak partisi berulang atau hitungan mustahil. Publikasi atomik mengikuti [gelombang 11](coding-wave11.md). Kode 2 menandakan kegagalan sumber. Kode 0 tetap mengharuskan pemeriksaan metrics_hold dan persetujuan rilis terpisah.

## Bukti dan sisa pekerjaan

- `bash scripts/test-isolated.sh tests/test_pilot_sources.py tests/test_pilot_feed.py --show-capture=no` lulus 10 tes, termasuk [eksekusi from_database](../../tests/test_pilot_sources.py) dengan transaksi PostgreSQL REPEATABLE READ, READ ONLY, penerimaan tanpa riwayat, konflik tenant dan publikasi idempoten.
- `.venv/bin/python -m unittest scripts.test_pilot_feed` lulus 2 tes, termasuk sanitasi kegagalan SQL. Ruff bersih untuk perubahan terkait.
- Di mobile, `flutter test --no-pub test/features/attendance/attendance_repository_test.dart test/core/sync/pilot_staging_test.dart` lulus 9 tes. Analyzer bersih untuk berkas terkait.

## Simulasi pelanjutan antar-eksekusi

[Helper opsional](../../mobile/tool/pilot_segments.dart) menyatukan beberapa hasil foreground untuk satu akun, binding, organisasi, lokasi, build, namespace, jendela dan jumlah segmen yang telah ditetapkan. Runner memanggil capture berurutan dari indeks nol lalu finish setelah jendela ditutup. Segmen sebelumnya harus ada dan berurutan. Slot yang masih pending setelah interupsi menggagalkan seluruh jendela agar percobaan yang hilang tidak dihitung sebagai keberhasilan. Hanya alias, waktu, hasil dan penanda urutan masuk ke nilai slot. Maksimum 100 segmen dan total 10.000 percobaan.

[Uji tiruan](../../mobile/tool/pilot_segments_test.dart) dijalankan dari mobile dengan `flutter test --no-pub tool/pilot_segments_test.dart`. Tiga tes lulus untuk pembuatan ulang objek runner, alias retry yang konsisten, jendela dan binding berbeda, kehilangan bagian akhir, pertukaran dan kerusakan segmen serta interupsi saat merekam. Slot menggunakan memori tiruan saja. Helper mensyaratkan penyimpanan rahasia dan terautentikasi dengan operasi compare-and-set atomik. Rantai digest memeriksa urutan dan tidak memberi jaminan autentisitas terhadap penulis penyimpanan yang tidak tepercaya.

**Sisa integrasi.** Penghubung penyimpanan aman aktual, pembuktian restart OS dan worker latar, pengiriman otomatis lintas proses serta konektor agregat vendor yang disetujui masih terbuka. Tidak ada penyimpanan nyata, SDK, worker baru atau pengiriman riwayat yang diaktifkan. Cakupan peserta, build serta waktu eligible_sync harus berasal dari pengamatan tepercaya. Tidak ada inferensi saat perangkat tidak melapor. Satu peserta hanya boleh mengikuti satu kelompok per jendela. Ulangi pengukuran dengan sumber operasional, verifikasi privasi, latihan piket dan bukti pemulihan resmi sebelum menilai kelulusan pilot.
