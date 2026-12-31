# Tiket 09 · GPS, kamera dan ruang Android

31 Desember 2026 · pemeriksa Codex · mobile 26d28ea dengan perubahan lokal · [Tiket](issues/09-performa.md) · [ADR 0025](../../docs/adr/0025-watermark-foto-operasional.md). Pengujian host dengan data sintetis, tanpa perangkat fisik, pengunggahan atau pelacakan nyata.

## Perubahan

- Sebelum foto dan melalui Bukti Saya → Penyimpanan Bukti, ruang tersedia di bawah 500 MB memicu peringatan dan di bawah 150 MB memicu status kritis. Perhitungan mengikuti satuan aplikasi 1 MB = 1.048.576 byte. Ketiadaan kanal Android tidak diartikan sebagai ruang cukup. Kegagalan arsip tetap memerlukan konfirmasi daring dan pemeriksaan koneksi. Penerimaan ditentukan oleh server.
- Bukti Saya menampilkan jumlah foto, ruang terenkripsi, jumlah belum dikonfirmasi dan estimasi unggah per kegiatan. Arsip baru menyimpan panjang JPEG sebagai metadata terenkripsi. Arsip lama memakai ukuran berkas terenkripsi sebagai perkiraan konservatif. Tidak perlu membuka isi foto untuk menghitung. Estimasi hanya untuk foto arsip pribadi yang belum dikonfirmasi. Angka ini tidak mencakup header, metadata transaksi, pengiriman ulang dan lampiran di luar arsip pribadi.
- Tombol cache mengosongkan cache gambar Flutter di RAM saja. Tidak ada penghapusan massal berkas, arsip atau antrean perangkat. Gunakan pengelolaan perangkat untuk membebaskan ruang berkas lain. Jangan hapus data aplikasi.
- Pencarian GPS pratinjau foto berhenti saat aplikasi tersembunyi, panel ditutup atau pengambilan selesai. Aturan akurasi, izin, waktu tunggu, SOS dan prioritas sinkronisasi tetap berlaku.
- Kompresi kini memakai satu rasio untuk kedua sisi agar foto potret dan lanskap tidak terdistorsi. Render watermark dibatasi sebelum alokasi piksel, maksimal 1600 pada kebijakan bawaan. Untuk gambar 4:3, satu permukaan RGBA 1600×1200 membutuhkan 7.680.000 byte dibanding 11.059.200 byte pada 1920×1440. Ini perhitungan alokasi, bukan pengukuran RAM aplikasi. JPEG asli untuk verifikasi wajah tetap terpisah, salinan byte kamera yang tidak perlu dihilangkan. Batas 1 MiB dan urutan kualitas tetap mengikuti ADR 0025.

## Uji host

Dari direktori mobile jalankan berikut.

```sh
flutter test --no-pub -r expanded test/proof_performance_test.dart test/proof_test.dart test/core/media/image_compressor_test.dart test/features/attendance/gps_recovery_test.dart test/features/biometric
python3 -m unittest discover -s tool -p test_performance.py
```

Kasus mencakup ruang 500, 499, 150, 149, 0 MB dan pembacaan tidak tersedia, estimasi lama dan baru, arsip tertunda setelah cache dikosongkan, penghentian GPS sebelum mendapat posisi, kompresi, penempatan watermark dan rasio potret serta lanskap. Pemeriksa profil diuji pada batas P95, beban berbeda, data tidak lengkap dan anggaran terlampaui. 30 tes Flutter dan tiga tes Python lulus dan Ruff bersih. Analisis sembilan berkas Dart bersih.

## Tindak lanjut pemilik perangkat

Gunakan [lembar fisik](physical-checklist.md), staging terisolasi dan bukti sintetis. Simulasikan tingkat ruang secara terkendali pada perangkat uji tanpa menghapus arsip. Periksa pratinjau, retake, keluaran saat pengiriman daring gagal dan keberadaan bukti setelah tersambung kembali. Pastikan GPS berhenti di latar belakang dan tidak menyala di luar tugas. Periksa teks dan arah setiap baris watermark pada foto swafoto serta kamera belakang. Ulangi lintas perangkat Q69 termasuk Android 7.

Ukur P95 pada RAM 3 GB melalui build profile, termasuk dari buka beranda sampai dapat dipakai, membuka kamera hingga pratinjau siap dan render hingga JPEG siap. Catat PSS pada kondisi normal, jumlah byte unduhan per perangkat, besar setiap JPEG adaptif serta penurunan baterai dengan kontrol setara selama 480 menit tanpa pengisian daya. Pisahkan pengukuran perjalanan dengan GPS kontinu. Simpan versi, lokasi uji anonim, jumlah sampel dan jendela pengukuran di register QA. Jalankan `python3 tool/performance.py profil.json` pada tiap kelompok dengan bentuk data berikut. Angka di bawah hanya contoh sintetis.

```json
{
  "ram_gb": 3, "duration_minutes": 480, "continuous_gps": false,
  "home_ms": [2800, 2900], "camera_ms": [1700, 1900],
  "compression_ms": [2400, 2800], "normal_ram_bytes": [198000000, 206000000],
  "download_bytes": 44000000, "photo_bytes": [360000, 410000],
  "app_drop_points": 8, "control_drop_points": 4,
  "watermark_readable": true, "verification_ok": true
}
```

Pengukuran memakai P95 peringkat atas, RAM normal maksimum dan selisih penurunan baterai. Sasaran ukuran rata-rata 250–500 KB dilaporkan terpisah karena keterbacaan dan kualitas verifikasi harus dipertahankan. Hasil alat tidak membuktikan keaslian observasi, akurasi biometrik atau kesiapan rilis. Kinerja fisik dan validasi lapangan tetap terbuka.
