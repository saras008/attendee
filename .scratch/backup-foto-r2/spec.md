# Backup Foto R2

## Disepakati pada putaran 1

- Admin memilih satu organisasi, satu klien, satu atau semua lokasi operasional klien tersebut, dan 1–7 hari inklusif selama foto masih tersedia.
- Pilih satu, beberapa, atau semua kategori. Absensi mencakup masuk dan pulang. Kategori lain meliputi patroli, kebersihan sebelum dan sesudah, serta temuan atau laporan masalah. Kecualikan registrasi wajah dan dokumen pribadi.
- Batasi akses pada Super Admin dan HR Admin dengan izin khusus backup. HR Admin hanya dalam organisasinya. Server memeriksa cakupan dan mencatat setiap unduhan dalam audit.
- Tampilkan jumlah foto dan estimasi ukuran sebelum memproses di latar belakang.
- Salin gambar asli R2 tanpa kompresi ulang. Susun menurut klien/lokasi/tanggal/kategori. Sertakan manifest.csv dengan identitas bukti, waktu dan status pencadangan.
- Pecah otomatis menjadi ZIP terenkripsi maksimal 250 MB per berkas. Hasil tersedia maksimal 24 jam sejak siap dan tidak melampaui kedaluwarsa sumber.
- Unduhan tidak menghapus foto sumber atau mengubah retensinya.

## Disepakati pada putaran 2

- Di Manajemen Sistem → Backup Foto, sediakan tab Buat Backup dan Riwayat Backup. Gunakan kotak centang untuk kombinasi kategori. Pratinjau menampilkan jumlah foto dan estimasi ukuran per kategori, total serta estimasi jumlah ZIP.
- Gunakan tanggal bertugas untuk seluruh shift termasuk yang melewati tengah malam. Jika tidak tersedia, gunakan tanggal pemotretan setempat dan tandai di manifest hanya jika klien dapat dipastikan.
- Cocokkan penugasan dan kontrak layanan saat kegiatan berlangsung. Kecualikan bukti yang kepemilikannya ambigu dengan peringatan tanpa membocorkan data klien lain.
- Coba ulang gangguan sementara maksimal tiga kali. Bedakan berhasil, gagal dan kedaluwarsa. Tawarkan Coba Lagi atau Lanjutkan Backup Sebagian, catat kekurangan dalam manifest dan beri status Selesai Sebagian. Jangan lewati pembatasan akses.
- Setiap ZIP memakai AES-256 dan kata sandi acak 16 karakter yang berbeda. Hanya pembuat yang masih berwenang dapat mengunduh. Wajib verifikasi ulang sebelum melihat kata sandi, sediakan tombol salin dan audit akses kata sandi serta unduhan.
- Proses berjalan setelah browser ditutup. Tampilkan Mengantre dan Memproses dengan progres dan opsi pembatalan, Perlu Konfirmasi untuk tinjauan, Selesai atau Selesai Sebagian untuk unduhan, Gagal untuk mencoba lagi, dan Kedaluwarsa untuk membuat ulang. Beri notifikasi dalam aplikasi saat siap.
- Simpan metadata riwayat 90 hari. Audit mengikuti kebijakan yang berlaku. Terapkan izin Backup Foto Internal sesuai ADR 0027.

## Disepakati pada putaran 3

- Versi pertama menyediakan backup manual. Pisahkan worker dan antrean dari rekap penagihan, gunakan kembali komponen ekspor yang sesuai. Pertahankan kemungkinan penjadwalan di masa depan. Backup ini melengkapi pencadangan infrastruktur dan basis data.
- Batas awal yang dapat dikonfigurasi melalui variabel lingkungan adalah 2 backup aktif global, 1 aktif dan 5 menunggu per organisasi, 5 pengambilan foto bersamaan per pekerjaan, 3 percobaan ulang, 250 MB per ZIP, 5 GB per permintaan dan 7 hari inklusif. Beri tahu admin bila antrean penuh. Tolak estimasi di atas batas total dengan saran mempersempit filter dan periksa ukuran aktual selama proses.
- Kemas bertahap satu ZIP pada satu waktu. Unggah ZIP terenkripsi ke bucket R2 privat yang sama di backups/{organization_id}/{backup_id}/part-001.zip dan seterusnya. Hapus bagian sementara lokal setelah unggahan berhasil. Kecualikan backups/ dari sumber. Bersihkan hasil kedaluwarsa otomatis. Salinan yang telah diunduh berada di perangkat admin.
- Gunakan ulang hasil aktif hanya untuk pembuat, kewenangan, organisasi, klien, lokasi, tanggal, kategori, daftar dan versi foto serta kelengkapan yang identik. Jangan perpanjang masa berlaku. Perubahan data memerlukan backup baru.
- Simpan progres tiap bagian yang berhasil diunggah. Setelah restart, validasi ulang akses dan sumber sebelum melanjutkan dari bagian berikut. Jika data berubah, minta pembuatan ulang.
- Setiap ZIP mandiri. Tampilkan ukuran, tindakan unduh dan akses kata sandi per bagian. Unduh Semua berjalan berurutan sesuai dukungan browser.
- Hitung SHA-256 tiap foto dan ZIP. Cantumkan checksum foto di manifest.csv dan sediakan checksums.sha256 untuk ZIP. Peringatkan jika foto rusak atau tidak terbaca.

## Disepakati pada putaran 4

- Menu Backup Foto di Laporan & tata kelola dekat Penyimpanan bukti menggantikan usulan Manajemen Sistem. Tampilkan hanya untuk pengguna berizin.
- Halaman responsif dengan pilihan kemarin (bawaan), hari ini (peringatan), tujuh hari terakhir atau tanggal manual. Periksa Data sebelum Buat Backup.
- Nama ZIP mencakup klien, lokasi, periode dan nomor bagian. Nama foto mencakup personel, jam, kegiatan dan identitas unik. Pertahankan format asli.
- Tiap bagian berisi README.txt dan manifest.csv dengan identitas bukti, klien, lokasi, personel, tanggal bertugas, waktu foto, kategori, nama berkas, ukuran, SHA-256 dan status. Jangan bocorkan kunci R2 atau informasi rahasia.
- Ingatkan admin menyimpan kata sandi terpisah di pengelola kata sandi. Salin Semua Password memerlukan verifikasi ulang. Hapus kata sandi saat kedaluwarsa.
- Hindari ZIP kosong. Bedakan data kosong, kedaluwarsa, ambigu dan penyimpanan tidak tersedia sesuai akses. Konfirmasi Hapus Backup hanya menghapus hasil sementara, riwayat dan audit tetap berlaku.
- Uji batas 1/7/8 hari, kategori gabungan, shift malam, isolasi organisasi dan klien, pembagian ZIP, batas total, enkripsi, percobaan ulang, restart, retensi, checksum, sumber tidak berubah, audit serta tampilan desktop dan mobile dengan data sintetis terisolasi.
