# Rancangan absensi Driver

> Untuk mode outsourcing, gunakan [spesifikasi Driver](driver-outsourcing.md) dan [ADR 0023](adr/0023-driver-outsourcing.md). Ketentuan kendaraan, perjalanan dan cadangan di bawah berlaku untuk mode lama.


Rancangan disetujui untuk implementasi bertahap. Lihat [alur, akses, kriteria penerimaan, dan tahapan teknis](absensi-driver-implementasi.md).

## Lingkup produk

[Layanan Driver](adr/0020-layanan-driver.md) mencakup pengemudi operasional, pimpinan, dan penempatan di klien. Pola kerja mencakup shift tetap, jam fleksibel, dan kerja berdasarkan perjalanan atau order.

Driver mencatat masuk dan pulang dengan GPS dan verifikasi wajah. Sistem mendukung absensi dari mana saja serta pembatasan lokasi sesuai penugasan. Rancangan juga mencakup perhitungan lembur, catatan perjalanan, kilometer awal dan akhir, serta foto kendaraan.

Pengelolaan biaya, penugasan kendaraan, pelacakan lokasi selama bertugas, dan daftar periksa kondisi kendaraan berada di luar tahap pertama.

Super Admin mengaktifkan layanan per organisasi. Organisasi tanpa layanan Driver mempertahankan tampilan dan alur lama. HR mengatur kategori operasional untuk pengaturan dan filter laporan. Kategori awal mencakup operasional, direksi, dan penempatan klien.

## Penempatan per klien

Driver yang ditempatkan di klien [bekerja khusus untuk satu klien](adr/0022-penempatan-driver-per-klien.md). Server wajib menolak order, perjalanan, dan BKO untuk klien lain meskipun lokasi sama atau jadwal tidak bentrok. Klien hanya dapat melihat ringkasan perjalanan untuk penempatannya sendiri.

Catat pengemudi, klien, lokasi yang diizinkan, dan periode berlaku. Setiap lokasi harus memiliki kontrak Driver aktif untuk klien tersebut pada tanggal penugasan. Cabang lain milik klien yang sama hanya boleh dipilih jika masuk dalam penempatan. Driver internal tetap dapat bekerja tanpa kontrak klien.

Untuk kategori penempatan klien, server memblokir absen masuk, penerimaan order, dan awal perjalanan sampai HR menetapkan penempatan aktif. Aturan ini tetap berlaku untuk kerja fleksibel dan panggilan tanpa jadwal. Driver internal dikecualikan dari syarat penempatan klien.

Jika pengemudi berhalangan, pilih pengganti dari pengemudi yang ditempatkan di klien yang sama, termasuk driver cadangan. Periksa cakupan lokasi pengganti.

Mutasi permanen memerlukan persetujuan HR dan tanggal efektif setelah penempatan lama berakhir. Jika perjalanan masih aktif atau pengemudi belum absen pulang pada tanggal efektif, tunda mutasi hingga periode kerja selesai. Pertahankan riwayat penempatan, kehadiran, perjalanan, dan lembur pada klien asal. Mutasi ini tidak mengubah jenis layanan pengemudi.

Saat mutasi berlaku, beri tahu supervisor klien asal tentang setiap order yang perjalanannya belum dimulai, termasuk order yang sudah diterima. Supervisor wajib mengalihkannya kepada pengemudi lain yang memenuhi syarat pada klien asal. Pengemudi yang sudah dimutasi tidak dapat menjalankan order tersebut.

## Kehadiran dan perjalanan

Satu periode kerja dimulai saat absen masuk dan berakhir saat absen pulang. Driver dapat standby sepanjang periode kerja tanpa perjalanan atau menjalankan beberapa perjalanan. Driver yang standby sepanjang shift tanpa perjalanan tetap tercatat hadir dan memperoleh jam kerja penuh sesuai jadwal. Kurangi waktu istirahat sesuai kebijakan dan laporkan durasi mengemudi serta standby secara terpisah. Lembur memerlukan persetujuan.

Jika kebijakan HR mengizinkan kerja fleksibel atau panggilan tanpa jadwal, sistem membuat penugasan saat driver memulai periode kerja. Penugasan ini menjadi acuan kehadiran, laporan, dan penggajian.

HR mengatur pola kerja dan mode lokasi per penempatan sesuai kebutuhan klien. Pilihan pola kerja meliputi shift tetap, fleksibel, dan panggilan berdasarkan order. GPS wajib direkam pada semua mode. Verifikasi wajah hanya wajib saat absen masuk dan pulang.

| Mode | Masuk | Pulang |
| --- | --- | --- |
| Bebas GPS (bawaan Driver) | Di mana saja | Di mana saja |
| Pool | Dalam radius pool klien | Dalam radius pool klien |
| Kombinasi | Dalam radius pool klien | Di mana saja |
| Lokasi khusus | Titik yang ditentukan | Titik yang ditentukan |

Driver dapat membuat perjalanan spontan sesuai kebijakan atau menjalankan order dari supervisor maupun PIC klien. PIC klien dapat mengirim order langsung melalui tab Driver di Portal Klien kepada pengemudi dalam cakupannya. Supervisor tetap memantau dan mengelola order tersebut.

Driver klien hanya boleh menggunakan kendaraan yang terdaftar untuk klien tersebut atau mendapat izin untuk melayaninya. Ketentuan ini berlaku juga untuk kendaraan sementara dan pengganti. Driver boleh berganti kendaraan antarperjalanan dalam cakupan klien yang sama.

Rute pulang-pergi dapat dicatat sebagai satu perjalanan dengan titik singgah opsional atau dua perjalanan terpisah. Saat memulai dan mengakhiri setiap perjalanan, driver mencatat angka dan foto odometer. Sistem merekam waktu dan koordinat GPS di kedua titik serta menghitung jarak tempuh dari selisih angka odometer.

Saat menunggu penumpang, driver memilih **Mulai Menunggu** lalu **Lanjutkan Perjalanan**. Perjalanan tetap aktif. Hitung waktu menunggu sebagai jam kerja, terpisah dari mengemudi dan standby. Tampilkan ketiganya dalam rekap produktivitas.

Konfirmasi penumpang saat penyelesaian perjalanan bersifat opsional menurut kebijakan klien dan secara bawaan tidak wajib. Jika diwajibkan, gunakan tanda tangan digital atau PIN sekali pakai. Driver tidak dapat memulai istirahat saat perjalanan aktif.

## Waktu kerja dan lembur

Periode kerja yang melewati tengah malam tetap mengikuti tanggal mulai tanpa absen ulang. Misalnya, Senin pukul 16.00 sampai Selasa pukul 02.00 tercatat pada Senin.

HR mengatur batas kerja normal. Untuk shift tetap, hitung waktu di luar jam terjadwal. Untuk pola fleksibel, hitung kelebihan durasi kerja normal. Untuk pola berbasis order, bandingkan akumulasi jam kerja termasuk standby dengan batas normal.

Driver internal menggunakan modul yang sama dengan driver klien. Alur pengajuan lembur mengikuti penempatan pada periode kerja terkait.

- **Driver klien** mengajukan lembur kepada PIC Utama. Setelah PIC Utama mengonfirmasi, supervisor memverifikasi dan HR memutuskan durasi akhir.
- **Driver internal** mengajukan lembur langsung kepada supervisor untuk diverifikasi sebelum HR memutuskan durasi akhir.

Jika PIC Utama menolak pengajuan, alasan wajib diisi. Pengemudi dapat memperbaiki dan mengajukan ulang kepada PIC Utama. Simpan seluruh versi pengajuan, keputusan, dan alasan penolakan.

Jika pengajuan masih menunggu konfirmasi PIC Utama, kirim pengingat otomatis setelah 24 jam sejak pengajuan dan eskalasi kepada supervisor serta HR setelah 48 jam. Status tetap menunggu konfirmasi PIC Utama. Hanya durasi yang disetujui HR masuk penggajian sesuai [aturan lembur](adr/0015-waktu-absensi-dan-lembur.md).

## Pencatatan dan pemeriksaan perjalanan

Setiap driver dan setiap kendaraan hanya boleh memiliki satu perjalanan aktif pada satu waktu. Order berikutnya dapat mengantre. Kendaraan boleh digunakan bergantian dengan riwayat penggunaan. Driver tidak dapat absen pulang selama perjalanan masih aktif. Dalam keadaan darurat, driver dapat mengajukan koreksi kepada supervisor.

Nomor polisi, tujuan, dan keperluan wajib diisi. Untuk perjalanan spontan, pengemudi juga wajib mencatat pemberi instruksi. Supervisor dan PIC klien terkait dapat memeriksa perjalanan tersebut. Nama penumpang dan catatan tambahan bersifat opsional. Foto odometer awal dan akhir wajib diambil langsung melalui kamera. Foto dari galeri ditolak.

Tolak angka akhir yang lebih kecil dari angka awal. Minta alasan jika angka awal berbeda dari catatan terakhir kendaraan. Tandai jarak tidak wajar untuk pemeriksaan. Hanya perjalanan bermasalah yang memerlukan persetujuan supervisor, termasuk ketidaksesuaian bukti, kilometer, atau waktu.

### Pengecualian dan koreksi

- Jika kendaraan rusak, driver memilih **Perjalanan Terhenti**. Catat alasan, foto bukti, GPS, waktu, dan kilometer terakhir jika tersedia. Beri tahu supervisor. Perjalanan dengan kendaraan pengganti menjadi perjalanan baru yang terhubung ke perjalanan terhenti.
- Setelah perjalanan selesai, driver mengajukan koreksi dengan alasan dan bukti. Supervisor menyetujui atau menolak. Pertahankan nilai asli dan riwayat perubahan tanpa mengizinkan penyuntingan langsung.
- Ingatkan driver saat estimasi terlewati. Beri tahu supervisor saat durasi melampaui batas kebijakan. Masukkan perjalanan yang masih aktif keesokan hari ke daftar pengecualian. Jangan mengisi waktu selesai atau kilometer akhir secara otomatis.

## Pencatatan luring

Untuk memulai perjalanan tanpa koneksi, driver harus memiliki izin luring yang diperoleh saat terhubung dan masih berlaku. Simpan bukti absensi dan perjalanan (foto, GPS, waktu, dan angka odometer yang relevan) secara terenkripsi di perangkat. Sinkronkan saat koneksi kembali dalam batas kebijakan, maksimal 24 jam sejak kejadian. Verifikasi bukti setelah sinkronisasi. Pemeriksaan mengikuti kebijakan yang berlaku, termasuk [ketentuan bukti kehadiran luring](adr/0010-pencabutan-akses-dan-kehadiran-luring.md).

Jika sinkronisasi menemukan perjalanan yang waktunya tumpang tindih untuk kendaraan yang sama, simpan kedua bukti dan tandai konflik untuk diselesaikan supervisor. Jangan menghapus bukti otomatis.

## Aplikasi Driver dan order

Beranda khusus di aplikasi seluler yang sama menyesuaikan tindakan dengan status driver. Tampilkan jam masuk, durasi bertugas, jumlah perjalanan, kilometer, durasi mengemudi dan standby, order berikutnya, serta riwayat hari ini. Sediakan navigasi Beranda, Order, Riwayat, dan Profil.

Saat supervisor atau PIC klien membuat order, driver menerima notifikasi. Driver dapat menerima atau menolak dengan alasan wajib saat menolak. Supervisor dapat mengalihkan order sebelum perjalanan dimulai.

HR memilih pemotongan istirahat otomatis atau pencatatan manual oleh driver melalui tombol mulai dan selesai istirahat. Jangan memotong waktu yang sama dua kali.

## Pengawasan dan akses klien

Dashboard supervisor di web dan aplikasi seluler menampilkan total driver, status kehadiran (belum absen, standby, dalam perjalanan, istirahat, sudah pulang), order menunggu, perjalanan bermasalah, dan pengajuan lembur. Sertakan waktu pada lokasi terakhir yang tercatat agar supervisor mengetahui usia informasi.

Portal Klien menyediakan tab Driver sejajar dengan Cleaning dan Security. Sesuai izin, klien melihat daftar pengemudi yang ditempatkan, kehadiran, status bertugas, kendaraan, dan ringkasan perjalanan miliknya. Jangan tampilkan foto wajah, nama penumpang, koordinat terperinci, atau data penggajian. Jika data historis mencakup beberapa klien dalam satu periode kerja, sembunyikan jam masuk dan pulang keseluruhan serta seluruh aktivitas klien lain. Server membatasi akses berdasarkan organisasi, klien, dan penempatan.

Satu klien dapat memiliki beberapa PIC. Server memeriksa peran dan cakupan penempatan untuk setiap tindakan.

| Peran di Portal Klien | Monitoring | Buat order | Konfirmasi atau tolak lembur |
| --- | --- | --- | --- |
| PIC Utama | Ya | Ya | Ya |
| PIC Operasional | Ya | Ya | Tidak |
| Viewer | Ya | Tidak | Tidak |

## Laporan

| Laporan | Isi |
| --- | --- |
| Rekap absensi | Kehadiran, keterlambatan, jam kerja |
| Logbook perjalanan | Tujuan, keperluan, kendaraan, waktu |
| Rekap kilometer | Jarak per driver dan kendaraan |
| Penggunaan kendaraan | Riwayat driver dan odometer |
| Lembur | Pengajuan, durasi, verifikasi, persetujuan |
| Produktivitas driver | Jumlah perjalanan, durasi mengemudi, menunggu, dan standby |
| Pengecualian | Ketidaksesuaian bukti dan koreksi |

Sediakan filter periode, klien, lokasi, kategori operasional, driver, dan kendaraan sesuai konteks laporan. Ekspor Excel dan PDF mengikuti [izin ekspor terpisah](adr/0005-akses-dan-periode-laporan.md).

## Kendaraan dan SIM

Admin mencatat nomor polisi, merek, tipe, jenis kendaraan, kepemilikan (perusahaan, klien, sewa, atau pribadi), serta status (aktif, perawatan, atau nonaktif). Kaitkan klien dan lokasi sesuai penempatan. Tahun, warna, dan foto kendaraan opsional. Sistem memperbarui odometer terakhir secara otomatis. Pengelolaan servis, pajak, dan biaya kendaraan di luar tahap pertama.

Blokir perjalanan baru dengan kendaraan berstatus perawatan atau nonaktif. Catat perubahan status dan pertahankan riwayat perjalanan.

Untuk kendaraan sementara, driver mengisi nomor polisi dan tipe. Jika kendaraan utama rusak, pengemudi dapat memakai pengganti yang belum terdaftar setelah supervisor menyetujui penggunaan sementara untuk klien tersebut. Izin berakhir saat periode kerja pengemudi selesai, termasuk bila melewati tengah malam. Untuk periode berikutnya, minta persetujuan baru atau gunakan kendaraan yang sudah terdaftar permanen untuk klien tersebut. Admin memverifikasi entri sementara sebelum memasukkannya ke daftar kendaraan permanen.

Admin menentukan golongan SIM yang diizinkan per jenis kendaraan. Blokir perjalanan baru bila golongan tidak sesuai. Data SIM mencakup nomor, golongan, masa berlaku, dan foto dokumen. Batasi akses dokumen kepada pihak berwenang. SIM kedaluwarsa menghalangi perjalanan baru, tetapi driver tetap dapat mencatat kehadiran. Jika masa berlaku habis di tengah perjalanan, peringatkan driver dan supervisor. Tetap izinkan pencatatan akhir perjalanan. Supervisor mengatur pengemudi pengganti bila diperlukan.

## Pengaturan HR dan tanggung jawab

Bagian Driver dalam Kebijakan Absensi mengikuti [pewarisan per aturan](adr/0014-pewarisan-kebijakan-absensi.md) dari organisasi, lokasi, hingga jabatan di lokasi. Rancangan Driver menambahkan pengaturan khusus per penugasan bila diperlukan.

HR mengatur pola dan durasi kerja normal, mode lokasi masuk dan pulang, radius, metode istirahat, ambang lembur, batas durasi perjalanan, batas kewajaran kilometer, serta izin perjalanan spontan, kendaraan sementara, dan pencatatan luring.

Supervisor penempatan bertanggung jawab atas operasional. Jika belum ditunjuk, tanggung jawab beralih kepada atasan langsung pengemudi. Jika keduanya tidak tersedia, alihkan pengajuan ke HR berwenang dan catat dalam audit. Verifikator dan pemberi persetujuan akhir lembur harus berbeda.

## Notifikasi

Kirim pemberitahuan dalam aplikasi dan melalui push notification.

| Kejadian | Penerima |
| --- | --- |
| Order baru atau dialihkan | Driver |
| Order diterima atau ditolak, odometer tidak sesuai | Supervisor |
| Durasi perjalanan melewati batas atau sinkronisasi bermasalah | Driver dan supervisor |
| Lupa absen pulang atau hasil persetujuan tersedia | Driver |
| Pengajuan lembur | PIC Utama pada tahap konfirmasi untuk penempatan klien, supervisor pada tahap verifikasi, HR pada tahap persetujuan akhir |
| Order belum dijalankan saat mutasi berlaku | Supervisor klien asal untuk pengalihan order |
| Konfirmasi lembur tertunda | PIC Utama setelah 24 jam, supervisor dan HR setelah 48 jam |
| SIM akan kedaluwarsa dalam 30, 14, atau 7 hari | Driver dan HR |

## SOS dan retensi bukti

Driver dapat melaporkan kecelakaan, kerusakan kendaraan, ancaman keamanan, kondisi medis, atau keadaan darurat lainnya. Pengiriman SOS memerlukan koneksi. Tampilkan status pengiriman dengan jelas. Kirim identitas driver, kendaraan, perjalanan aktif bila ada, waktu, dan koordinat GPS terakhir yang tersedia kepada supervisor.

HR mengatur masa simpan secara terpisah untuk foto odometer, foto kendaraan, dokumen SIM, bukti koreksi dan kejadian darurat, serta data perjalanan dan rekap historis. Periksa kebijakan retensi dan pemeriksaan yang masih berlangsung sebelum menghapus bukti.

## Integrasi dan perpindahan layanan

Gunakan data karyawan, autentikasi, shift, penggajian, dan hak akses yang sudah ada. Tampilkan menu Driver hanya jika organisasi menggunakan layanan Driver dan pengguna berwenang. Server memeriksa kedua syarat tersebut.

Menu utama **Driver** di sidebar memuat delapan tab sesuai izin pengguna.

| Tab | Isi |
| --- | --- |
| Dashboard | Ringkasan operasional Driver |
| Penempatan | Klien, lokasi, periode berlaku, cadangan, dan mutasi |
| Penjadwalan | Shift dan pengganti |
| Kendaraan | Data kendaraan dan penanggung jawab |
| Perjalanan | Order dan riwayat perjalanan |
| Monitoring | Status pengemudi yang bertugas dan pemeriksaan pengecualian |
| Administrasi | SIM dan pengaturan operasional |
| Laporan | Kehadiran, perjalanan, kilometer, dan lembur |

- Dashboard memuat Monitoring Driver. Master Data memuat Kendaraan.
- Tambahkan Perjalanan Driver di Persetujuan, Laporan Driver di Laporan, dan Pengaturan Driver di Kebijakan Absensi.

HR memilih karyawan Manpower yang akan berpindah ke Driver, satu per satu atau secara massal. Tampilkan pratinjau dampak sebelum konfirmasi, tetapkan tanggal efektif, dan simpan riwayat perubahan. Pertahankan layanan asal pada catatan absensi historis. Jika tanggal efektif jatuh saat penugasan berjalan, pertahankan layanan dan kebijakan lama hingga penugasan berakhir. Terapkan layanan baru pada penugasan berikutnya sesuai [riwayat layanan](adr/0021-riwayat-layanan-absensi.md).
