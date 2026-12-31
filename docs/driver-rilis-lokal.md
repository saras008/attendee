# Administrasi, absensi dan laporan Driver hingga tahap 8

Paket ini untuk verifikasi lokal. Lihat [cakupan rilis](absensi-driver-implementasi.md) dan [kriteria aktivasi](#tahap-8--validasi-rilis-dan-pemulihan) sebelum merencanakan aktivasi. Migrasi tidak mengaktifkan organisasi apa pun.

## Konfigurasi lingkungan terisolasi

1. Gunakan PostgreSQL dengan PostGIS dan Redis khusus uji. Pastikan konfigurasi tidak menunjuk ke database atau penyimpanan yang digunakan bersama. Fixture pytest membongkar tabel. Pakai data sintetis dan biarkan tujuan push serta SMTP kosong.
2. Sediakan `DRIVER_DOCUMENT_KEY` melalui lingkungan API. Nilainya berupa 32 byte acak yang dikodekan base64. Jangan pakai kunci biometrik atau rahasia login. Simpan cadangan kunci secara terpisah. SIM dan foto kendaraan yang sudah disimpan tidak bisa dibaca dengan kunci berbeda. Rotasi memerlukan enkripsi ulang dan belum diotomatisasi.
3. Periksa `alembic heads`. Migrasi `0081_driver_placements` mengikuti `0080_driver_retention`. Migrasi 0081 menambah penempatan dengan larangan periode tumpang tindih, peran PIC, dan riwayat konfirmasi lembur. Jalankan `alembic upgrade head` hanya pada database uji yang telah diverifikasi. Saat memakai Compose, startup API menjalankan migrasi.
4. Periksa `docker compose config --quiet`. Dalam lingkungan lokal yang terisolasi, layanan `driver-transfers` mengikuti kesehatan API dan menggunakan image backend. Periksa `docker compose ps driver-transfers` dan `docker compose logs --tail=50 driver-transfers`. Jangan menjalankan worker kedua melalui cron.
5. Di luar Compose, `python -m app.jobs.driver_transfers` menjalankan loop. `python -m app.driver.transfers` menjalankan satu siklus. Worker hanya memperbarui heartbeat setelah semua organisasi berhasil. Pemeriksaan kesehatan gagal bila heartbeat berusia 240 detik atau lebih. Kesalahan satu organisasi tidak menghentikan proses organisasi lainnya.

## Penyiapan penempatan dan PIC setelah migrasi 0081

1. Tinjau kategori pengemudi, lokasi karyawan, dan kontrak Driver bersama HR. Migrasi tidak menyimpulkan klien dari lokasi atau perjalanan lama. Akun klien yang sudah terhubung mulai sebagai Viewer. Pertahankan kategori **Penempatan klien** untuk pengemudi yang tidak boleh bertugas internal.
2. Aktifkan layanan dan tambahkan kontrak Driver di **Lokasi operasional**. Di **Driver → Penempatan**, pilih satu klien dan satu kontrak per lokasi yang diizinkan. Tanggal akhir inklusif. Jika kontrak berakhir, isi tanggal akhir penempatan paling lambat pada akhir kontrak.
3. Hubungkan akun Viewer yang sesuai dan tetapkan PIC Utama untuk setiap klien sebelum mengaktifkan alur lembur. Akses Viewer mencakup layanan lain pada klien yang sama sesuai izin akun. PIC Operasional dapat memberi order. Hanya PIC Utama yang memutuskan konfirmasi awal.
4. Gunakan **Penjadwalan** untuk shift mingguan dan penugasan pos atau pengganti. Untuk mutasi, tetapkan akhir penempatan lama lalu setujui periode baru tanpa tumpang tindih. Periksa worker `driver-transfers` untuk aktivasi tertunda, pengalihan order, serta pengingat 24 dan 48 jam.
5. Perbarui aplikasi mobile bersama server. Perjalanan spontan memerlukan pemberi instruksi. Pastikan server dan aplikasi menggunakan kontrak penempatan yang sama. Selesaikan perjalanan dan sinkronkan antrean lama sebelum perpindahan versi.
6. Uji penolakan lintas klien dengan dua kontrak di satu lokasi. Uji peran PIC, pengajuan ulang, izin kendaraan, mutasi, dan BKO menggunakan `tests/test_driver_placements.py` pada database sekali pakai. Downgrade 0081 diblokir jika data penempatan, peran PIC atau riwayat konfirmasi perlu dipertahankan.

## Uji portal

- Super Admin membuka **Driver → Administrasi Driver** dan memilih organisasi uji. Verifikasi nama sebelum mengaktifkan. HR hanya melihat organisasi dengan layanan aktif yang berada dalam kewenangannya. Muat ulang sesi HR setelah aktivasi.
- Di **Pengaturan HR**, tetapkan jenis kendaraan dan golongan SIM yang diterima sebelum menambah kendaraan aktif. Pengaturan dasar lokasi berlaku saat tidak ada aturan khusus penugasan. Mode bebas tetap mewajibkan GPS dan wajah. Izin luring tetap dibatasi oleh kebijakan induk dan perangkat.
- Di **Perpindahan**, pilih maksimal 500 karyawan Manpower. Periksa pratinjau dan tanggal menurut zona waktu organisasi. Karyawan dengan kehadiran terbuka atau roster berjalan tetap di layanan lama sampai penugasan selesai. Konfirmasi tidak dapat dibatalkan lewat portal.
- Di **Kendaraan**, periksa penolakan nomor polisi duplikat, perubahan status dan persetujuan kendaraan sementara. Untuk menguji pengajuan sementara gunakan akun Driver dan `POST /api/v1/driver/organizations/{organization_id}/temporary-vehicles` dengan properti `plate` serta `model`. Pengajuan hanya diterima bila diizinkan HR.
- Di **SIM pengemudi**, gunakan gambar sintetis JPEG, PNG atau WebP berukuran 64–2048 piksel per sisi dan maksimal 2 MB. Periksa **Cek kendaraan** dengan SIM yang sesuai, golongan berbeda, masa berlaku habis, dan kendaraan perawatan. Tombol **Lihat SIM** membaca dokumen terpisah dan mencatat akses.
- Pengingat H-30, H-14 dan H-7 masuk ke kotak notifikasi karyawan dan HR organisasi. Pengiriman push bergantung pada konfigurasi dan layanan eksternal. Jangan menguji dengan penerima nyata.

## Batas rilis

- Server memeriksa SIM, penempatan, status kendaraan dan konflik penggunaan saat perjalanan dimulai. Supervisor menyetujui kendaraan sementara di Monitoring. Izin hanya berlaku sampai pengemudi absen pulang.
- Mode kerja, durasi normal, metode istirahat, izin perjalanan spontan, izin tanpa jadwal, serta batas durasi dan jarak diterapkan oleh server. Ambang lembur hanya berlaku jika kebijakan induk mengaktifkan lembur.
- Data SIM dan foto kendaraan terenkripsi pada database. HR menjalankan retensi melalui API setelah meninjau daftar bukti. Tanpa konfigurasi, bukti tetap tersimpan. Uji pemulihan cadangan beserta kunci sebelum memakai data nyata.
- Uji perangkat fisik dan layanan push sebelum aktivasi.
- Untuk mundur setelah data disimpan, pulihkan cadangan lingkungan uji beserta kuncinya. Downgrade 0080 memerlukan arsip kosong dan bukti asli lengkap. Downgrade 0079 menghapus izin, bukti luring yang belum lengkap, serta SOS Driver. Downgrade 0078 menghapus koreksi, hasil pemeriksaan perjalanan dan identitas verifikator. Downgrade 0077 menghapus order dan perjalanan serta tidak dapat dijalankan jika masih ada kontrak Driver. Downgrade 0076 menghapus penugasan otomatis. Downgrade 0075 akan menghapus data registrasi.

## Hasil verifikasi lokal migrasi 0081

- Pada PostGIS sementara, migrasi sampai 0081, penurunan ke 0080 tanpa data penempatan, dan migrasi ulang ke 0081 berhasil. Tes API meliputi Driver, roster, matriks shift, kontrak lokasi dan portal klien. Pengikatan perangkat dinonaktifkan hanya untuk proses pengujian API.
- Seluruh 172 tes web, 5 skenario Chromium dengan API simulasi, serta 12 tes Flutter Driver lulus. Pemeriksaan tipe web dan analisis Flutter Driver lulus. Build Webpack berhasil. Turbopack gagal membuka port lokal saat memproses CSS.

## Hasil verifikasi lokal tahap sebelumnya

- PostgreSQL/PostGIS sementara berhasil menjalankan seluruh migrasi hingga 0075, turun ke 0074, lalu naik ke 0075. Siklus worker mandiri dan pemeriksaan heartbeat lulus. Konfigurasi kedua berkas Compose divalidasi dengan nilai contoh untuk domain dan alamat kontak. Stack produksi tidak dijalankan.
- Rangkaian regresi mencakup 38 tes Driver, roster, kebijakan dan kehadiran. Setelah penambahan pengingat dan pemeriksaan SIM, 9 tes khusus Driver lulus. Kedua rangkaian memiliki cakupan yang tumpang tindih. Fixture login menggunakan DEVICE_BINDING_REQUIRED=false hanya pada proses tes. Pengikatan perangkat produksi tetap perlu diuji.
- Di direktori frontend, jalankan `npm run typecheck` dan `npm test -- 'src/app/(portal)/driver/page.test.tsx' src/lib/auth/permissions.test.ts`. Sebanyak 19 tes lulus. ESLint untuk halaman Driver dan pengujian terkait lulus.
- Build lokal yang terverifikasi menggunakan `npm run build -- --webpack`. Build Turbopack bawaan gagal membuka port pada pemrosesan CSS di lingkungan ini. Skrip build proyek tidak diubah. Uji ulang build bawaan di CI sebelum rilis.
- Pengujian Chromium pada lebar 390 dan 1366 piksel menggunakan data sintetis dan respons API simulasi. Jalankan `PLAYWRIGHT_BASE_URL=http://127.0.0.1:3967 npx playwright test e2e/driver.spec.ts` dengan server lokal pada alamat tersebut. Pengujian ini tidak menggantikan uji integrasi portal dengan backend dan perangkat fisik.

## Tahap 3 di lingkungan lokal

Gunakan organisasi uji aktif, akun karyawan Driver dengan wajah sintetis terdaftar dan layanan biometrik uji. Arahkan aplikasi Flutter ke API lokal. Beranda membaca `GET /api/v1/driver/dashboard` untuk akun sendiri. Membaca beranda tidak membuat sesi verifikasi atau penugasan.

1. Tanpa jadwal, periksa penolakan sebelum HR memberi izin. Setelah diizinkan, absen masuk membuat satu penugasan otomatis. Hari libur eksplisit tetap diblokir.
2. Periksa lokasi pool, titik khusus, bebas dan kombinasi. Kombinasi mewajibkan radius pool saat masuk. Semua mode memerlukan GPS dan wajah saat masuk dan pulang.
3. Saat standby, mulai istirahat manual. Pastikan absen pulang diblokir sampai istirahat diakhiri. Untuk metode otomatis, durasi shift didahulukan, lalu nilai HR jika durasi shift kosong atau nol. Nilai bawaan HR nol menit. Perubahan konfigurasi setelah masuk berlaku pada periode berikutnya.
4. Periksa jam lokasi dan tanggal kerja shift malam, lalu pulang tanpa perjalanan. Buka Riwayat dan cocokkan waktu kerja bersih. Periksa tab Order dan metrik perjalanan sesuai bagian berikutnya.

Tes otomatis menggunakan PostGIS sementara dan widget Flutter. Uji perangkat fisik tetap diperlukan untuk kamera, GPS, pengikatan perangkat dan pemulihan jaringan. Jangan menonaktifkan pengikatan perangkat di produksi.

## Tahap 4 di lingkungan lokal

Gunakan dua akun Driver sintetis, supervisor yang menaungi keduanya, serta dua kendaraan aktif yang sesuai golongan SIM. Sediakan kunci dokumen uji untuk menyimpan foto dan tanda tangan. Migrasi tidak menyalakan layanan. Semua jalur berikut memakai awalan `/api/v1/driver`.

1. Supervisor membuat order lewat `POST /orders` dengan `employee_id`, `office_id`, `contract_id` opsional dan `route` berisi `destination` serta `purpose`. Periksa antrean lewat `GET /orders?office_id=…`. Pengalihan lewat `POST /orders/{id}/assign` meminta respons ulang. Supervisor juga dapat mengatur order melalui portal Pengawasan Driver.
2. Di tab Order, coba tolak tanpa alasan lalu tolak dengan alasan. Alihkan dan terima order. Mulai saat standby. Untuk perjalanan spontan, Driver mengisi tujuan, keperluan, dan pemberi instruksi. Pilih kontrak Driver aktif untuk penempatan klien. Untuk menguji tanda tangan, tandai klien di pengaturan HR sebelum perjalanan dimulai.
3. Uji `POST /trips` bersamaan dengan kendaraan sama. Hanya satu permintaan berhasil. Coba menunggu, melanjutkan dan mencatat singgah melalui `/trips/{id}/events`. Selama aktif, istirahat dan pulang diblokir. Coba satu rute dengan singgah dan dua rute terpisah.
4. Pada `/trips/{id}/finish`, uji odometer turun, foto tidak valid, tanda tangan wajib dan SIM yang habis setelah mulai. Akhiri perjalanan terhenti dengan alasan dan foto lalu pilih kendaraan pengganti. Periksa hubungan perjalanan dan selisih kilometer. Bukti di `GET /trips/{id}/evidence/{kind}` terbatas pada pemilik atau supervisor sesuai cakupan. Gunakan `start`, `end` atau `signature`.
5. Worker yang sama dengan perpindahan Driver memasukkan pengingat estimasi dan peringatan durasi serta pergantian hari ke kotak masuk. Perjalanan tidak ditutup otomatis. Uji pengiriman push fisik sebelum aktivasi.
6. Jalankan `pytest -q tests/test_driver_trips.py` hanya pada PostGIS khusus tes yang boleh dikosongkan. Dari mobile jalankan `flutter test --no-pub test/features/driver`.

Aplikasi menggunakan kamera belakang tanpa pilihan galeri. API menolak sumber selain `camera`, memeriksa berkas gambar dan menerima GPS terbaru. Deklarasi sumber dan lokasi dari perangkat belum membuktikan keaslian foto pada klien yang dimodifikasi. Tanda tangan berupa gambar di layar. Uji sensor, kualitas gambar, izin dan perilaku saat koneksi terputus pada perangkat fisik sebelum rilis.

## Tahap 5 di lingkungan lokal

Gunakan akun uji terpisah untuk Driver, supervisor penempatan, atasan langsung dan dua HR organisasi. Izin `driver.monitor` berasal dari server. Perbarui sesi uji setelah mengubah peran. Jangan menjalankan fixture pytest pada basis data bersama.

- Di web, buka **Driver → Monitoring**. Pada aplikasi seluler, gunakan ikon mobil di bagian atas. Periksa jumlah pengemudi, status, order menunggu, pemeriksaan dan lembur. Waktu koordinat adalah waktu pengambilan bukti terakhir. Tidak ada pelacakan GPS terus-menerus. Dasbor meminta data baru setiap 30 detik saat aktif.
- Tab **Order** di web mendukung pembuatan dan pengalihan sebelum perjalanan dimulai. Tab mobile supervisor menampilkan status. Pemilihan pemeriksa mengutamakan supervisor penempatan aktif, kemudian atasan langsung dengan peran supervisor, lalu HR organisasi. Audit menyimpan jalur keputusan termasuk `hr_fallback`.
- Dari beranda Driver, buka **Koreksi & lembur**. Untuk perjalanan selesai atau terhenti, usulkan perubahan tujuan, keperluan atau angka odometer akhir dengan alasan dan foto kamera. Hanya satu usulan aktif per perjalanan. Buka tab **Pemeriksaan** dengan akun pemeriksa, periksa bukti dan isi catatan sebelum mengambil keputusan. Jika ada anomali perjalanan, keputusan atas anomali itu terpisah dari keputusan koreksi.
- Nilai awal, bukti, alasan, perubahan dan keputusan lama tetap tersimpan. Nilai efektif muncul di riwayat Driver. Riwayat lengkap tersedia di `GET /api/v1/driver/trips/{id}/corrections`. Mengoreksi perjalanan lama tidak boleh mengganti odometer dari perjalanan yang lebih baru. Koreksi yang tertunda mencegah penguncian periode terkait.
- Coba ajukan 50 menit lembur dari absensi yang memenuhi syarat. Untuk penempatan klien, minta PIC Utama mengembalikan pengajuan dengan alasan, lalu konfirmasi revisi yang diajukan kembali. Pengemudi internal langsung masuk ke tahap verifikasi. Verifikasi supervisor hanya mengisi waktu dan identitas verifikator. Status basis data tetap `pending` dan penggajian kosong. HR lain dapat menyetujui 45 menit, sehingga penggajian menerima 45 menit. Jika HR juga menjadi verifikator pengganti, diperlukan akun HR kedua untuk persetujuan akhir. Periode penggajian yang sudah terkunci tidak dapat diubah.
- Tes lokal mencakup `tests/test_driver_reviews.py`, `tests/test_driver_trips.py`, `tests/test_editions.py`, `tests/test_reports_api.py::test_overtime_decision_scope`, `flutter test --no-pub test/features/driver` di mobile dan `npm test -- 'src/app/(portal)/driver' src/lib/auth/permissions.test.ts` di frontend.

## Tahap 6 di lingkungan lokal

Gunakan basis data PostGIS sekali pakai, akun sintetis dan perangkat pribadi yang sudah terikat ke akun. Aktifkan kebijakan luring di pengaturan HR Driver dan kebijakan absensi induk sebelum memulai periode kerja. Konfigurasi server `ATTENDANCE_OFFLINE_WINDOW_MINUTES` dan kebijakan menentukan batas yang lebih pendek, maksimal 1.440 menit per kejadian. Jangan menonaktifkan pemeriksaan perangkat di produksi.

### Absensi dan perjalanan

1. Buka sesi absensi ketika masih terhubung. Putuskan jaringan setelah server menerbitkan izin dan sebelum pengiriman bukti. Kembalikan jaringan dan periksa status menunggu pemeriksaan. Sesi wajah dan izin memiliki batas waktu pengambilan bukti tersendiri.
2. Setelah absen masuk disetujui, pilih **Siapkan perjalanan luring** saat standby atau **Siapkan order luring** untuk order yang diterima. Tentukan kendaraan dan penempatan ketika masih terhubung. Izin hanya untuk satu perjalanan dan tidak mencadangkan kendaraan. Perjalanan yang sudah dimulai lewat jalur daring tidak beralih otomatis ke jalur luring.
3. Putuskan jaringan. Mulai sebelum izin habis, ambil foto langsung, catat odometer dan GPS. Uji menunggu, melanjutkan, singgah serta menyelesaikan perjalanan. Bukti disimpan dalam berkas terenkripsi per akun dan perangkat, dengan kunci di penyimpanan aman platform. Aplikasi menandatangani setiap kejadian memakai kunci perangkat. Ringkasan beranda saat luring mengikuti data terakhir saat izin dibuat.
4. Sambungkan kembali. Buka beranda atau pilih **Sinkronkan sekarang**. Sinkronisasi juga dijadwalkan melalui pekerja latar belakang bila sistem operasi mengizinkan. Pekerja hanya mengirim ulang. Beranda membersihkan antrean setelah server mengonfirmasi semua nomor urut. Penolakan atau kedaluwarsa tidak menghapus bukti. Jangan hapus aplikasi atau data lokal jika masih ada bukti tertunda. Perangkat yang ditangguhkan tidak mendapat akses sinkronisasi normal.
5. Periksa hasil di **Pengawasan Driver → Pemeriksaan**. Semua perjalanan luring membutuhkan pemeriksaan. Uji dua Driver dengan kendaraan sama dan waktu tumpang tindih. Periksa kedua bukti serta tanda bentrok. Perjalanan luring tidak mengubah odometer kendaraan secara otomatis saat pengiriman. Setelah disetujui, pembaruan hanya boleh dilakukan jika tidak menimpa pemakaian berikutnya.

### SOS dan pemberitahuan

- Pilih **Darurat / SOS** dan jenis insiden. Aplikasi mencoba mengambil GPS terbaru, lalu server memakai lokasi bukti terakhir jika tersedia. Waktu GPS dan waktu pengiriman ditampilkan terpisah. Periksa nomor polisi dan perjalanan aktif bila tersedia. Jika tidak ada koordinat, dashboard menyatakan lokasi belum tersedia.
- Matikan jaringan sebelum menekan **Kirim sekarang**. Pastikan tidak ada pesan berhasil dan tidak ada pengiriman ulang otomatis. Periksa status sebelum mengirim ulang secara manual. Jika respons hilang, percobaan ulang dalam layar yang sama memakai ID permintaan yang sama. Konfirmasi server berbeda dari tanggapan petugas.
- Di portal atau aplikasi supervisor, tanggapi SOS dan tandai selesai. Pastikan pengguna di luar cakupan tidak menerima detail. Periksa kotak **Notifikasi Driver** di aplikasi.
- Pekerja notifikasi yang tersedia di API mengirim lewat **gateway HTTPS** bila `POLICY_PUSH_URL` dan `POLICY_PUSH_TOKEN` dikonfigurasi. Uji lokal menggunakan transport simulasi dan memeriksa pengiriman ulang dengan kunci yang sama setelah respons 503. Pengiriman sampai perangkat memerlukan gateway terkonfigurasi, pemetaan pengguna ke perangkat dan pengujian nyata. Jangan gunakan kredensial produksi untuk pengujian.
- Jalankan tes terisolasi `tests/test_driver_offline.py`, `tests/test_attendance_continuity.py`, `tests/test_device_sessions.py`, `tests/test_guard_notifications.py`, serta tes tahap 5. Di mobile jalankan `flutter test --no-pub test/features/driver test/features/attendance`. Catat hasil pengujian fisik Android untuk kamera, GPS, penyimpanan aman, pemulihan jaringan, penghematan daya dan push sebelum rilis.

## Tahap 7 — Laporan Driver

Gunakan **Laporan & tata kelola → Laporan Driver** pada organisasi uji yang sudah aktif. Laporan operasional dihitung saat diminta. Perjalanan aktif dan koreksi yang masuk setelah layar dimuat dapat mengubah angka ekspor. Gunakan periode selesai saat membandingkan berkas.

- Pilih rentang 1–366 hari berdasarkan tanggal awal tugas. Rekap absensi, produktivitas dan lembur memakai lokasi absensi. Logbook, kilometer, penggunaan kendaraan dan pengecualian memakai lokasi perjalanan dan menyediakan filter klien serta kendaraan. Rekap kilometer menjumlahkan jarak yang memiliki odometer akhir dan mengecualikan perjalanan yang ditolak. Nilai koreksi yang disetujui berlaku di laporan.
- Filter layanan menggunakan layanan saat masuk dan riwayat perpindahan untuk data lama. Kategori operasional disimpan saat masuk sejak tahap 7. Untuk catatan lama tanpa kolom tersebut dalam snapshot, laporan memakai kategori SIM saat ini.
- Klien khusus Driver masuk ke Portal Driver. Klien dengan beberapa layanan memilih Driver pada Portal Klien. Laporan menghitung kehadiran per pengemudi, tanggal dan lokasi berdasarkan kontrak saat absen, termasuk standby. Untuk data lama tanpa kontrak pada absensi, hanya perjalanan yang terkait kontrak yang dapat menjadi dasar atribusi.
- Uji dua klien di satu lokasi pada tanggal yang sama. Periksa bahwa akun klien tidak memiliki akses ke bukti biometrik, penggajian, atau data pihak lain. Nonaktifkan kontrak sintetis dan ulangi ekspor. Pastikan server menolak permintaan. Periksa juga bahwa Korlap dapat membaca tanpa mengekspor.
- Jalankan `tests/test_driver_reports.py`, `tests/test_client_portal.py` dan `tests/test_driver_mobile.py` hanya pada PostGIS sekali pakai. Di frontend jalankan `npm test -- 'src/app/(portal)/driver' src/lib/auth/permissions.test.ts` dan `npm run typecheck`.

## Tahap 8 — Validasi rilis dan pemulihan

Jalankan dari akar repositori dengan lingkungan Python proyek, Docker lokal dan image `postgis/postgis:16-3.5` serta `redis:7.4-alpine` yang sudah tersedia. Dua perintah berikut membuat container terpisah, memakai port acak di loopback dan menghentikan container miliknya saat keluar. Keduanya mengabaikan alamat database dan Redis proyek. Tidak ada volume database proyek yang dipasang. Jangan menjalankan fixture pytest langsung ke database bersama.

```bash
docker compose config --quiet
.venv/bin/alembic heads
bash scripts/driver_release_local.sh rehearse
bash scripts/driver_release_local.sh tests
```

Untuk mengulang kasus tertentu, tambahkan jalur pytest setelah `tests`, misalnya `tests/test_driver_release.py`. Pengujian API memakai bukti sintetis, menonaktifkan pengikatan perangkat pada konfigurasi dasar dan mengosongkan tujuan push serta SMTP. Uji luring menggunakan perangkat uji dan layanan pengiriman simulasi.

### Pemeriksaan migrasi

1. Simulasi mulai di 0071 dengan dua organisasi. Tiga catatan memiliki roster Security, Cleaning, dan Manpower yang cocok. Satu catatan tidak memiliki bukti layanan.
2. Setelah migrasi, cocokkan ID, jumlah catatan, menit kerja, keterlambatan dan lembur per organisasi, lokasi, tanggal dan layanan. Pastikan aktivasi tetap mati. Catatan tanpa bukti tetap memiliki nilai layanan kosong.
3. Untuk pemeriksaan HR pada salinan uji yang diizinkan, jalankan `scripts/driver_hr_review.sql` melalui psql dengan variabel `-v organization_id=<UUID>` untuk satu organisasi. Cocokkan ID catatan dengan dokumen penugasan. Jangan mengisi layanan lama berdasarkan jabatan atau layanan saat ini. Batasi daftar kepada HR organisasi tersebut.
4. Pulihkan cadangan 0071 ke database lain. Periksa versi dan rekap. Pada salinan hasil migrasi, aktifkan hanya organisasi sintetis, jalankan satu siklus penjadwal dan periksa heartbeat. Ulangi pemrosesan satu kali. Verifikasi hanya satu perpindahan dan satu audit. Pulihkan cadangan setelah perpindahan ke database lain, lalu cocokkan ulang rekap, audit dan aktivasi.

### Pemeriksaan aplikasi

```bash
(cd frontend && npm test -- 'src/app/(portal)/driver' 'src/app/(portal)/attendance/live' 'src/app/(portal)/reports' src/lib/auth/permissions.test.ts)
(cd frontend && npm run typecheck && npx --no-install eslint 'src/app/(portal)/driver' e2e/driver.spec.ts && npm run build -- --webpack)
(cd mobile && flutter analyze --no-pub lib/features/driver test/features/driver)
(cd mobile && flutter test --no-pub test/features/driver test/features/attendance test/features/home/dashboard_screen_test.dart)
```

Ulangi uji Chromium di bagian portal dengan server lokal. Pastikan akun Viewer hanya dapat membaca dan hanya PIC Utama dapat mengonfirmasi atau mengembalikan lembur kliennya. Pada pengujian API, jam sintetis disesuaikan sebelum absen pulang untuk mewakili 10 jam kehadiran. Harapkan 120 menit mengemudi, 180 menunggu, 240 standby, 60 istirahat dan 540 menit kerja. Untuk kebijakan fleksibel dengan target 480 menit dan lembur aktif, periksa 60 menit lembur sebelum persetujuan. Uji juga absen masuk dan pulang ketiga layanan lama dalam organisasi yang mengaktifkan Driver.

### Keputusan aktivasi dan pemulihan

- Tahan aktivasi bila ada selisih rekap, kebocoran cakupan, bukti yang tidak dapat dibaca, kegagalan pemulihan, atau penjadwal yang tidak sehat. Sebelum penerapan nyata, uji perangkat fisik, GPS, kamera, pengikatan perangkat, pengiriman SOS dan notifikasi dengan penerima uji. Uji kapasitas serta waktu pemulihan pada salinan yang mewakili ukuran lingkungan tujuan.
- Sebelum migrasi, catat revisi aplikasi, versi skema, titik waktu cadangan dan hasil rekonsiliasi. Pastikan cadangan database, penyimpanan bukti dan kunci enkripsi yang sesuai dapat dipulihkan bersama. Uji pemulihan di target terpisah. Simulasi lokal hanya memulihkan PostgreSQL.
- Bila migrasi gagal sebelum aktivasi, tahan penulisan, pertahankan salinan kegagalan dan validasi hasil pemulihan sebelum mengalihkan aplikasi. Perhitungkan semua penulisan sejak cadangan, termasuk dari layanan lama.
- Setelah ada transaksi Driver, jangan downgrade atau menghapus riwayat. Hentikan perluasan aktivasi dan koordinasikan penghentian penulisan serta penjadwal dengan operasional. Sediakan jalur darurat pengganti untuk pengemudi yang masih bertugas. Pertahankan database dan bukti terbaru. Utamakan perbaikan yang kompatibel dengan skema aktif. Jika pemulihan diperlukan, cocokkan transaksi setelah titik pemulihan, absensi terbuka, perjalanan, audit, bukti dan persetujuan sebelum layanan dibuka kembali.

## Uji API Driver setelah migrasi 0081

Gunakan awalan `/api/v1/driver` dan data sintetis. Perubahan pengaturan memerlukan HR organisasi atau Super Admin. Simpan versi terkini dari `GET /organizations/{organization_id}/registry` saat mengirim pengaturan ke `PUT /organizations/{organization_id}/settings`.

### Pewarisan dan lembur

`overrides` berisi satu entri per lokasi atau pasangan lokasi dan jabatan. Setiap entri memerlukan `office_id` dan boleh menyertakan `position_id`. Isi hanya aturan yang berubah. Server menerapkan aturan organisasi, lalu lokasi, lalu jabatan di lokasi. Aturan absensi yang diterbitkan untuk cakupan lebih spesifik mengalahkan nilai umum Driver. Pada tingkat yang sama, nilai khusus Driver menang. Lokasi khusus pada penugasan tetap didahulukan. Pembatasan luring dari kebijakan absensi tetap berlaku.

Uji `work_mode=order` dan `normal_minutes=480` pada roster 08.00–18.00. Dengan lembur aktif, ambang 30 menit dan batas harian 720 menit, hasil tanpa istirahat adalah 120 menit lembur. Istirahat 60 menit mengurangi hasil menjadi 60 menit. Waktu standby termasuk dalam waktu kerja. Verifikasi supervisor dan keputusan HR tetap diperlukan.

### Perangkat hilang dan SIM

Jika awal perjalanan sudah tersinkron tetapi perangkat hilang, pemeriksa penempatan mengambil `offline_permit_id` dari `GET /monitor`. Kirim `POST /offline/{key}/recover` dengan `reason` dan `ended_at` berzona waktu. Waktu akhir harus berada antara kejadian terakhir dan waktu server. Pemeriksa tidak boleh memproses perjalanannya sendiri. Server menyimpan perjalanan terhenti dengan tanda `manual_recovery` dan mempertahankan bukti awal. Angka dan foto odometer akhir tetap kosong. Tinjau melalui antrean pemeriksaan perjalanan. Perangkat lama tidak boleh meneruskan perjalanan setelah pemulihan.

Worker Driver memeriksa tanggal SIM menurut zona waktu organisasi. Saat masa berlaku terlewati di perjalanan aktif, pengemudi dan pemeriksa menerima pemberitahuan satu kali per perjalanan. Pengemudi dapat menyelesaikan perjalanan. Untuk perjalanan luring, server memerlukan setidaknya bukti awal yang telah disinkronkan.

### Retensi oleh HR

Atur `retention_days` dalam hari penuh untuk setiap jenis. Kunci yang tidak diatur menahan penghapusan. Mengirim objek kosong menonaktifkan seluruh penghapusan. Pengaturan lama tetap tersimpan bila kolom ini dihilangkan.

| Jenis | Mulai dihitung | Cakupan |
| --- | --- | --- |
| `license`, `vehicle` | Penggantian dokumen | Versi terdahulu. Dokumen aktif tetap tersedia. Baca arsip dengan `GET /organizations/{organization_id}/documents/{kind}/{key}?version=...`. |
| `odometer` | Perjalanan berakhir | Foto awal dan akhir |
| `correction` | Keputusan pemeriksa | Bukti foto koreksi |
| `emergency` | Penyelesaian SOS | Catatan SOS yang telah selesai |
| `trip` | Perjalanan berakhir | Riwayat perjalanan, tanda tangan dan riwayat koreksi setelah seluruh foto kedaluwarsa dan dihapus. Proses perjalanan pengganti dahulu. Rekap perjalanan dihitung ulang dari data yang tersisa. |

1. Kirim `POST /organizations/{organization_id}/retention` dengan `version` pengaturan terbaru dan `kind`. Pratinjau mengembalikan hingga 100 ID tanpa menghapus data.
2. Periksa ID, lalu kirim ulang dengan `ids` yang dipilih dan `preview=false`. Server memeriksa ulang versi, masa simpan dan pemeriksaan aktif. Perubahan kondisi membatalkan seluruh permintaan. Tindakan penghapusan tercatat dalam audit.
3. Perjalanan aktif, izin yang sedang berjalan, SOS terbuka, koreksi, pengecualian dan persetujuan yang tertunda dapat menahan bukti terkait. Kebijakan ini tidak menghapus absensi, data penggajian, audit, order, cadangan, atau salinan hasil ekspor.
