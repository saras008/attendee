# Sematkan watermark permanen pada foto operasional

Agar konteks foto tetap terbaca saat berkas dibuka di luar aplikasi, sematkan watermark pada gambar akhir untuk absensi masuk dan pulang, patroli, kebersihan, serta perjalanan Driver. Kecualikan foto registrasi wajah dan dokumen pribadi.

Cantumkan nama petugas, nama lokasi penugasan, lintang dan bujur aktual perangkat saat pemotretan, serta tanggal dan jam hingga detik beserta zona waktu lokasi kerja. Saat luring, pertahankan waktu pemotretan meski sinkronisasi terjadi pada hari lain. Gunakan teks putih di kiri bawah dengan latar hitam transparan dan ukuran sesuai resolusi.

Jika kegiatan mewajibkan GPS dan koordinat belum tersedia, blokir pemotretan dan tampilkan tombol **Coba Lagi**.

Jika GPS opsional dan koordinat tidak tersedia, izinkan pemotretan dan tulis **GPS tidak tersedia**. Jangan mengganti posisi perangkat dengan koordinat lokasi penugasan.

## Kamera dan hasil foto

Tampilkan jenis kegiatan beserta area atau pos jika relevan, akurasi GPS bila tersedia, dan nama organisasi dalam ukuran kecil di kanan atas. Jika nama lokasi tidak ada, tampilkan “Lokasi penugasan tidak tersedia” dan pertahankan koordinat aktual bila tersedia.

Tampilkan watermark pada pratinjau kamera dengan jam yang diperbarui setiap detik dan koordinat mengikuti pembacaan GPS. Kunci data saat pemotretan. Pastikan tulisan tegak pada foto potret maupun lanskap dan tidak tercermin pada swafoto. Di HP, gunakan satu tahap kompresi setelah penyematan watermark. Pertahankan strategi adaptif yang sudah ada dengan batas 1600 piksel dan 1 MiB. Coba kualitas JPEG 85, 75, 65, lalu 55 pada skala 100%, 80%, dan 60% sesuai kebutuhan. Setiap percobaan memakai piksel hasil render tanpa mengompresi ulang JPEG sebelumnya. Jika kompresi adaptif dinonaktifkan, ekspor langsung ke JPEG kualitas 85 dengan sisi terpanjang maksimal 1920 piksel. Tampilkan hasil dengan pilihan **Foto Ulang** dan **Gunakan Foto** sebelum pengiriman.

## Pengelolaan bukti

Foto digunakan untuk membuktikan kegiatan petugas. Sebelum penggunaan pertama, minta persetujuan petugas atas penggunaan nama, koordinat dan waktu. Jelaskan tujuan, masa simpan, pihak yang dapat mengakses foto dan cara meminta penghapusan. Hindari memotret pihak yang tidak berkepentingan.

Gunakan identitas akun terautentikasi. Server memvalidasi lokasi dan waktu, termasuk saat menerima kiriman luring. Watermark sendiri tidak menjamin keaslian bukti.

Petugas dapat melihat foto sendiri, supervisor hanya foto anggota dalam pengawasannya, HR hanya dalam lingkup kewenangannya, dan admin organisasi hanya dalam organisasinya. Tolak akses klien dan organisasi lain. Catat setiap penayangan dan unduhan dalam log audit.

Simpan hanya hasil ber-watermark sebagai bukti. Hapus foto asli setelah pemrosesan dan verifikasi wajah bila diperlukan. Jangan otomatis menyimpan foto ke galeri. Enkripsi antrean luring. Hapus foto secara otomatis setelah masa simpan organisasi berakhir, maksimal 90 hari.

## Pembanding untuk validasi manual

Pertahankan salinan lokal foto ber-watermark setelah pengiriman berhasil agar petugas dapat memperlihatkan bukti saat server mengalami gangguan. Pisahkan masa simpan bukti dari status antrean pengiriman. Foto yang tersimpan tidak dengan sendirinya mengesahkan absensi atau memperpanjang batas pengiriman dalam [ADR 0010](0010-pencabutan-akses-dan-kehadiran-luring.md).

## Arsip Bukti Saya

Berikan nomor bukti unik saat pemotretan, termasuk saat luring. Cantumkan nomor pada watermark dan gunakan nomor yang sama untuk mencocokkan salinan lokal dengan bukti di server.

Pada perangkat pribadi, tampilkan semua foto operasional milik petugas di **Bukti Saya** dengan filter kegiatan, tanggal, jam, lokasi dan status pengiriman atau peninjauan. Arsip terenkripsi tetap tersedia setelah keluar dari akun. Saat server tidak tersedia, hanya pemilik yang sebelumnya terautentikasi boleh membuka arsip lewat autentikasi lokal. Jangan buat arsip pribadi di perangkat bersama atau kios.

Batasi penyimpanan lokal foto absensi hingga 90 hari dan kegiatan lain hingga 30 hari. Batas server tetap 90 hari. Ikuti masa simpan organisasi jika lebih pendek. Hanya petugas pemilik foto absensi yang dapat mengekspor foto dari arsip pribadi ke galeri atau membagikannya secara manual setelah peringatan privasi.

Izinkan pemilik membuka arsip luring dengan biometrik atau PIN perangkat hingga tujuh hari sejak verifikasi server terakhir. Blokir akses begitu aplikasi mengetahui pencabutan perangkat.

Tampilkan ruang terpakai per kegiatan, jumlah foto dan jumlah yang belum terkirim. Peringatkan petugas saat ruang hampir habis. Jangan menghapus bukti tertunda untuk mengosongkan ruang. Penghapusan manual dari arsip lokal memerlukan konfirmasi, sinkronisasi berhasil dan tidak adanya validasi yang sedang berjalan. Bukti server tetap tersimpan sesuai kebijakan.

## Pengaturan organisasi

Di **Pengaturan → Watermark & Bukti Foto**, admin organisasi dapat mengatur nama organisasi dan akurasi GPS pada watermark (keduanya tampil secara bawaan), logo organisasi (tersembunyi secara bawaan), serta izin membagikan foto absensi sendiri (aktif secara bawaan). Masa simpan awal mengikuti batas maksimum masing-masing jenis penyimpanan dan hanya dapat diatur dalam batas tersebut. Catat perubahan di log audit.

Watermark, nama petugas, koordinat bila tersedia, tanggal dan waktu, nomor bukti serta fasilitas validasi manual selalu wajib.

## Validasi manual absensi

Jika foto sudah dikirim tetapi catatan absensi tidak ditemukan, petugas dapat memilih bukti, mengisi alasan dan menyiapkan pengajuan secara luring. Kirim saat server tersedia. Supervisor memeriksa bukti dan memutuskan sesuai kewenangan serta aturan persetujuan yang berlaku. Simpan riwayat keputusan dan cegah absensi ganda.

Jika gangguan melewati batas pengiriman luring 24 jam, petugas tetap dapat mengajukan bukti yang masih tersedia melalui validasi manual. Wajibkan pemeriksaan supervisor dan persetujuan HR. Verifikasi integritas foto dan tanda tangan digital perangkat. Tandai kegagalan verifikasi sebagai **Perlu tinjauan** dan cegah pengesahan langsung.

Jika catatan asli muncul kembali, cocokkan nomor bukti, petugas, penugasan dan jenis absensi dalam organisasi yang sama. Pertahankan satu catatan dan seluruh riwayat pemeriksaan. Serahkan konflik kepada supervisor. Untuk periode payroll terkunci, ikuti prosedur pembukaan kembali dengan persetujuan atau revisi resmi menurut [ADR 0005](0005-akses-dan-periode-laporan.md).

Tampilkan riwayat pemotretan, penyimpanan, pengiriman, penerimaan dan keputusan kepada pemilik bukti dan pemeriksa sesuai kewenangan. Batasi detail audit internal. Jika petugas menolak persetujuan privasi, arahkan ke supervisor untuk proses alternatif. Petugas dapat meminta penghapusan melalui HR. Catat keputusan agar dapat diaudit.

## Konsekuensi

Nama dan koordinat tetap terlihat pada salinan yang sudah beredar meski akses aplikasi dicabut. Aplikasi tidak dapat menjamin penghapusan salinan yang telah diekspor. Ketentuan pengelolaan bukti ini juga mencakup foto kebersihan sesuai [ADR 0001](0001-cleaning-evidence-photo-contract.md).

## Batas penerapan dan pemulihan

Terapkan hanya pada pemotretan baru. Saat petugas memilih **Gunakan Foto**, arsipkan sebelum pengiriman. Kedaluwarsa antrean tidak menghapus arsip. Jika ruang penuh, tawarkan pengiriman daring dengan peringatan bahwa arsip lokal belum tersimpan. Saat luring jangan menyatakan berhasil tanpa penyimpanan. Pada perangkat pengganti yang disetujui, pemilik dapat mengunduh kembali foto yang masih tersedia di server.

Pisahkan status pengiriman (Tersimpan Lokal, Menunggu Sinkronisasi, Sedang Mengirim, Diterima Server, Gagal Kirim) dari pemeriksaan (Perlu Tinjauan, Validasi Diajukan, Disetujui, Ditolak beserta alasan). Hormati batas pengiriman yang lebih singkat sesuai kebijakan. Tolak otomatis bukti dengan tanda tangan tidak valid. Investigasi oleh supervisor dan HR memerlukan bukti pendukung independen. Ingatkan keduanya pada H-7, H-3 dan H-1 untuk pemeriksaan yang belum selesai tanpa memperpanjang retensi foto.

## Urutan implementasi dan penerimaan

1. Kamera bersama dengan pratinjau dan watermark permanen yang terbaca pada kedua orientasi.
2. Arsip terenkripsi terpisah dari antrean dengan Bukti Saya per pemilik.
3. Absensi, patroli, kebersihan dan Driver menggunakan kamera bersama. Kecualikan registrasi wajah dan SIM.
4. Periksa integritas dan idempotensi saat sinkronisasi.
5. Validasi manual supervisor dan HR untuk bukti tanpa catatan.
6. Konfigurasi per organisasi dan audit di dashboard.
7. Uji daring, luring, gangguan server, isolasi pengguna, pencabutan dan retensi.
