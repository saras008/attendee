# Rekap kehadiran berfoto untuk penagihan

Admin internal meminta ekspor mingguan atau bulanan secara manual untuk satu klien di satu lokasi operasional. Admin menyerahkan rekap bulanan kepada klien sebagai lampiran penagihan. Pilihan satu atau semua jenis layanan tetap mengikuti batas klien dan lokasi yang dipilih.

Sematkan foto masuk dan pulang per penugasan dalam PDF. Untuk memudahkan pemeriksaan, kelompokkan PDF menurut jenis layanan dan gunakan 25 personel per PDF secara bawaan, maksimal 50. Kurangi jumlahnya untuk sisa kelompok atau agar PDF muat dalam ZIP. Kemas hasil dalam satu atau beberapa ZIP mandiri, masing-masing maksimal 250 MB.

## Batas distribusi

Penyerahan lampiran oleh admin merupakan pengecualian terbatas terhadap pembatasan foto klien dalam [ADR 0005](0005-akses-dan-periode-laporan.md) dan [ADR 0025](0025-watermark-foto-operasional.md). Klien tetap tidak memperoleh akses langsung ke bukti melalui aplikasi. Penghapusan bukti di server tidak menarik kembali salinan yang telah diserahkan.

Izin lampiran berfoto dinonaktifkan secara bawaan untuk setiap kontrak layanan. Pihak berwenang mengaktifkannya sesuai kontrak dan persetujuan penggunaan data. Server memeriksa cakupan admin dan izin kontrak. Lampiran menggunakan watermark lengkap, termasuk nama, lokasi, koordinat GPS bila tersedia, waktu dan nomor bukti. Izin harus mencakup seluruh informasi yang tampak pada gambar.

Jika pilihan semua jenis layanan mencakup kontrak tanpa izin, beri tahu admin tentang pengecualian tersebut dan minta konfirmasi untuk melanjutkan dengan kontrak yang diizinkan. Keluarkan seluruh data kontrak tanpa izin dari PDF, ringkasan dan ZIP.

## Isi dan pemeriksaan

- Susun satu halaman bukti per personel per minggu kalender Senin–Minggu. Dalam rekap bulanan, batasi minggu pertama dan terakhir pada tanggal bertugas dalam bulan tersebut.
- Tampilkan pasangan foto masuk dan pulang terpisah untuk setiap penugasan pada tanggal bertugas yang sama. Gunakan halaman lanjutan bila perlu agar foto dan watermark tetap terbaca.
- Awali setiap PDF dengan ringkasan bagi personel dalam berkas itu. Sertakan satu ringkasan keseluruhan dalam ZIP. Tampilkan jumlah personel, kewajiban hadir, status kehadiran dan kelengkapan bukti sesuai izin. Kecualikan alasan sakit dan dokumen medis.
- Sediakan kolom tanda tangan manual **Dibuat oleh**, **Diperiksa oleh**, dan **Diketahui oleh Klien** pada halaman ringkasan.
- Bila bukti tidak lengkap, tampilkan peringatan dan minta konfirmasi admin sebelum melanjutkan ekspor. Tandai kekurangan pada PDF tanpa mengubah status kehadiran. Konfirmasi ini tidak mengesampingkan batas akses.

## Pengesahan dan identitas dokumen

Admin dapat membuat DRAFT kapan saja dengan penanda DRAFT yang jelas. FINAL hanya tersedia setelah periode disahkan dan dikunci sesuai [ADR 0005](0005-akses-dan-periode-laporan.md). Koreksi setelah pengesahan menghasilkan revisi resmi dengan nomor versi baru dan riwayat perubahan.

Cantumkan nomor dokumen unik, penyedia jasa, klien, lokasi, jenis layanan, periode, tanggal pembuatan, nomor revisi dan nomor halaman pada setiap halaman. Contoh nomor dokumen adalah `ATT/2026/12/ABC/JKT/SEC/001`.

Gunakan A4 potret dengan logo, nama dan alamat penyedia jasa dari pengaturan organisasi serta nomor kontrak terkait.

Jika foto kedaluwarsa, izinkan salinan ulang FINAL dengan angka resmi, nomor revisi dan riwayat yang tetap sama. Tandai salinan ulang sebagai **Bukti foto tidak lengkap** dan tuliskan **Foto kedaluwarsa** pada posisi foto yang sudah dihapus. Pembuatan salinan tidak memperpanjang masa simpan.

## Verifikasi dan penyerahan

Cantumkan kode QR hanya pada halaman ringkasan FINAL. Halaman verifikasi hanya menunjukkan apakah dokumen masih berlaku, sudah direvisi atau dicabut. Jangan tampilkan foto, identitas personel, koordinat atau tautan unduhan. Status nomor dokumen tidak membuktikan bahwa isi PDF yang diterima belum diubah.

Enkripsi setiap ZIP dengan AES-256 dan kata sandi acak unik per ZIP. Admin menyampaikan kata sandi melalui saluran terpisah dari berkas. Uji kompatibilitas dengan perangkat penerima sebelum peluncuran.

## Riwayat ekspor

Tampilkan pembuat, waktu pembuatan, progres, ukuran berkas, waktu kedaluwarsa dan riwayat unduhan sesuai kewenangan. Izinkan pembatalan saat mengantre atau diproses, unduhan saat siap, percobaan ulang setelah gagal dan pembuatan ulang setelah kedaluwarsa.

## Pemrosesan dan masa simpan

Setelah absensi, buat salinan kecil di latar belakang agar pengiriman absensi tidak menunggu dan ekspor berulang tidak perlu mengompresi ulang foto asli. Target kualitas standar adalah 30–50 KB per foto. Uji keterbacaan watermark pada ukuran cetak.

Simpan foto absensi di server selama 61 hari dan hapus pada hari ke-62. Salinan kecil mengikuti izin dan waktu kedaluwarsa foto sumber. ZIP kedaluwarsa pada batas yang lebih awal antara 24 jam sejak siap diunduh dan waktu kedaluwarsa pertama dari seluruh foto di dalamnya. Unduhan ulang tidak memperpanjang batas ini.

Gunakan kembali ZIP yang masih aktif hanya bila organisasi, cakupan akses, izin kontrak, filter, data termasuk kelengkapan bukti, status dokumen dan versi laporan tetap sama. Server memeriksa ulang otorisasi setiap unduhan.

## Wewenang ekspor berfoto

Server mewajibkan izin ekspor berfoto tersendiri dan memeriksa organisasi, lokasi serta kontrak. Hak berikut merupakan batas maksimum setiap peran.

| Peran | Unduh DRAFT | Unduh FINAL yang disahkan | Sahkan |
|---|---|---|---|
| Super Admin, HR Admin | Ya | Ya | Ya |
| Office Admin, BUJP Admin | Ya | Ya | Tidak |
| Supervisor | Ya | Tidak | Tidak |
| Auditor, Korlap, Squad Leader, Employee, Client Viewer | Tidak | Tidak | Tidak |

Pisahkan pemeriksa dan pemberi persetujuan. Terapkan enkripsi, retensi, izin kontrak dan audit yang sama pada DRAFT. Beri watermark diagonal **DRAFT — BELUM DISAHKAN** dan **Tidak untuk penagihan** pada setiap halaman, termasuk ringkasan.

## Operasi dan pemulihan

Jalankan ekspor pada worker terpisah dari API absensi. Batas awal yang dapat dikonfigurasi adalah satu ekspor aktif dan lima menunggu per organisasi, dua aktif di seluruh server, serta lima pengambilan foto bersamaan per pekerjaan.

Untuk gangguan sementara, ulangi pengambilan foto yang gagal maksimal tiga kali. Jika tetap gagal, tampilkan **Perlu Konfirmasi** dengan jumlah dan rincian kegagalan. Admin dapat mencoba lagi atau menerima bukti tidak lengkap. Catat keputusan dalam audit. Bedakan kegagalan sementara dari kedaluwarsa dan jangan izinkan konfirmasi melewati penolakan akses.

Pekerjaan berlanjut meski admin meninggalkan halaman atau keluar. Saat siap, beri notifikasi dalam aplikasi dan indikator Riwayat Ekspor dengan waktu kedaluwarsa aktual. Tombol **Lihat Password** memerlukan autentikasi ulang. Catat setiap akses dalam audit. Kata sandi acak 16 karakter berbeda untuk setiap ZIP dan tidak boleh muncul dalam nama berkas, notifikasi atau log.
