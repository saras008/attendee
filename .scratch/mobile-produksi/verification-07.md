# 07 · Verifikasi SOS

Lingkungan lokal macOS, perubahan belum dikomit atas repo 0bab090 dan mobile 26d28ea. Data sintetis, tanpa panggilan, push produksi, atau perangkat fisik.

## Pengujian yang dapat diulang

- Dari mobile, `flutter test --no-pub test/features/emergency test/features/driver/driver_offline_test.dart -r expanded` lulus 9/9. Analisis Flutter terfokus setelah koreksi lint tidak menemukan masalah. Uji antrean terenkripsi dengan kunci berulang, status akhir akun sendiri setelah dua pembacaan, pembedaan penerimaan server dan petugas, kontak kosong, lintas lokasi, lintas perusahaan, nomor tidak valid dan kanal telepon tiruan. SOS Driver tetap daring dan pengulangan manual.
- Dari frontend, `npm test -- 'src/app/(portal)/dashboard/sos-signal.test.tsx' 'src/app/(portal)/dashboard/page.test.tsx'` lulus 15/15. Jam tiruan memperlihatkan SOS pada t=3,2 detik dan peringatan gangguan pembaruan ketika permintaan berikutnya gagal.
- Dari akar repo, `scripts/test-isolated.sh tests/test_guard_routes.py -k sos -q` lulus 2/2 pada PostGIS sekali pakai untuk konfirmasi penerimaan, duplikasi, cakupan serta transisi operator. API menampilkan satu SOS dalam kurang dari lima detik setelah server menerima, tetap satu setelah pengiriman ulang dan hilang dari agregat aktif setelah diselesaikan. Ekspektasi header uji disesuaikan agar menerima kebijakan private, no-store dari middleware. Dua peringatan deprekasi berasal dari alat tes.

## Batas dan tindak lanjut

Ringkasan memeriksa agregat SOS Guard setiap tiga detik pada tab aktif, terpisah dari data kritis 30 detik, operasional dan tren lima menit. Sumber SOS Driver tetap pada Pengawasan Driver. Polling ini jalur sementara. Pengiriman langsung dari server sesuai ADR 0029 dan pengukuran menyeluruh ≤5 detik pada jaringan pilot masih terbuka. Waktu pada pengujian API dan jam tiruan web diukur terpisah.

Pemilik perangkat dapat memakai tenant uji dengan kontak sintetis tunggal dan operator yang sudah diberi tahu. Pastikan dialer menampilkan nomor lokasi lalu tutup tanpa menelepon. Untuk lokasi kosong atau ambigu, periksa pesan pengganti. Kontak diambil saat daring, tidak disimpan permanen. Putus jaringan, ajukan satu SOS uji, sambung ulang dan cek satu laporan. Bandingkan waktu penerimaan server dengan tampilan pertama Ringkasan di tab aktif. Lanjutkan penerimaan, penanganan dan penyelesaian oleh operator. Buka kembali aplikasi dan lihat status terakhir. Rekam durasi dan hasil tanpa nomor telepon, koordinat, identitas atau token.
