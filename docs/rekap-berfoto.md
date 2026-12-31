# Rekap kehadiran berfoto

[Keputusan penagihan](adr/0026-rekap-berfoto-untuk-penagihan.md) dan [spesifikasi final](../.scratch/rekap-berfoto/spec.md) berlaku untuk ekspor manual. Semua kontrak baru dan lama mulai dengan izin nonaktif.

## Aktivasi

1. Bangun ulang API dan worker dengan dependensi di requirements.txt, lalu terapkan migrasi Alembic sampai `0090_photo_exports`. Terapkan pembaruan web bersama API. Jangan menjalankan fixture pengujian pada basis data operasional.
2. Siapkan penyimpanan privat dan pengambilan bukti absensi. Gunakan profil R2 aktif yang sama pada API dan worker. Backend lokal memerlukan direktori bukti bersama. Siapkan ruang sementara privat untuk gambar, semua PDF dan satu ZIP per pekerjaan. Jangan publikasikan bucket.
3. Buat kunci Fernet khusus dengan pengelola rahasia. Pasok kunci yang sama sebagai `PHOTO_EXPORT_KEY` untuk API dan worker. Pertahankan sampai seluruh ZIP aktif kedaluwarsa. Jangan simpan kunci di repositori. Siapkan faktor autentikasi web petugas untuk verifikasi ulang.
4. Isi `PHOTO_VERIFY_URL` dengan alamat HTTPS portal yang diakhiri `/api/backend/reports/photos/verify`. Untuk pengujian dengan APP_ENV=development, alamat HTTP yang diizinkan hanya `http://localhost:3000/api/backend/reports/photos/verify`. QR lokal hanya dapat dibuka pada mesin yang menjalankan portal. Uji akses QR dari luar sesi. QR memeriksa status edisi, tanpa memeriksa integritas berkas.
5. Aktifkan profil Compose `photo-reports` dan layanan `photo-worker` atau jalankan `python -m app.phase6.photos.worker` sebagai proses terpisah. Pantau kegagalan pratinjau, ruang sementara, antrean, umur pekerjaan dan penghapusan kedaluwarsa. Worker harus tetap aktif untuk pembersihan ZIP. Batasi sisa objek yatim melalui aturan siklus hidup khusus prefiks `reports/` di bucket privat.
6. Buka **Laporan → Rekap**, pilih lokasi lalu **Rekap berfoto**. HR atau Super Admin memilih klien dan mengaktifkan izin per kontrak setelah memeriksa persetujuan distribusi termasuk GPS. Lakukan sebelum periode dikunci. Aktifkan hanya kontrak dengan atribusi personel yang dapat dibuktikan.

## Pemeriksaan sebelum penagihan

Gunakan DRAFT untuk pemeriksaan. Bandingkan jumlah penugasan dengan roster dan keterangan bukti yang hilang. Data tanpa penugasan yang dapat dikaitkan secara unik dikecualikan. Driver tanpa roster membutuhkan referensi kontrak pada catatan absensi. Supervisor terbatas pada bawahan langsung. Laporan menghitung penugasan yang tercakup dan mencantumkan status absensi, tidak menghitung nominal tagihan.

FINAL membutuhkan edisi non-payroll dengan tanggal persis sama, disahkan dan dikunci setelah fitur diaktifkan. Edisi lama tanpa rincian beku tidak dapat menghasilkan FINAL. Gunakan prosedur revisi resmi bila perlu. Tanggal bertugas menentukan minggu dan bulan. Salinan ulang mempertahankan revisi resmi dan menandai foto kedaluwarsa.

Tiap ZIP dapat dibuka terpisah. Gunakan pembaca ZIP yang mendukung AES-256. Uji perangkat penerima dan hasil cetak A4 sebelum pengiriman. Sampaikan kata sandi terpisah. Aplikasi tidak mengendalikan berkas yang telah diunduh.

## Batas operasional

- Foto absensi baru mengikuti batas server 61 hari sejak diterima atau kebijakan lebih pendek. Migrasi tidak menghapus foto lama secara retroaktif. Ekspor membatasi kelayakan bukti lama menjadi 61 hari. Salinan kecil ikut dihapus saat bukti sumber dibersihkan.
- Izin diubah, bukti kedaluwarsa atau data berubah dapat menyebabkan unduhan ditolak sebelum 24 jam. Buat ulang dari Riwayat Ekspor. Kegagalan sementara saat membaca gambar dapat dicoba lagi atau diterima dengan catatan kekurangan.
- Batas awal tersedia di .env.example. Pengukuran lokal dengan `python -m scripts.benchmark_photo_exports` menggunakan JPEG sintetis berulang untuk 500 personel, 26 hari dan 20 PDF detail. Pengukuran tidak mencakup ringkasan keseluruhan, antrean, API, jaringan R2 atau unduhan. Ukur kembali pada staging dengan satu dan dua organisasi sambil membandingkan latensi p95 dan kesalahan absensi terhadap kondisi tanpa ekspor.

## Hasil pengukuran lokal

Pada satu proses macOS, 26.000 penempatan JPEG sintetis berukuran 44.821 byte menghasilkan 20 PDF detail dan 5 ZIP terenkripsi dengan total sekitar 1,175 GB. Waktu 26,55 detik dan memori puncak 266 MiB berlaku untuk tahap pembuatan dokumen lokal saja. JPEG uji yang sama dipakai berulang melalui nama berkas berbeda. Angka tersebut tidak memprediksi waktu unduh R2 atau latensi layanan absensi.

Pengujian pembanding pada 60.084 byte per gambar menghasilkan 7 ZIP dalam 31,01 detik dengan penyandian ASCII85 dimatikan pada worker. Penyandian bawaan menghasilkan 10 ZIP dalam 290,17 detik. Gunakan hasil ini sebagai acuan pengukuran ulang, bukan jaminan kapasitas produksi.
