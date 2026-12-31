# Smart Attendance

Istilah operasional untuk pemantauan kehadiran dan penugasan di lokasi kerja.

## Language

**Shift terjadwal**:
Satu penugasan personel di lokasi kerja untuk rentang waktu tertentu. Dua penugasan pada hari yang sama dihitung sebagai dua shift.

**Template shift**:
Rancangan shift milik tepat satu **Lokasi operasional** yang dapat dipakai ulang untuk menyusun **Shift terjadwal** di lokasi tersebut. Template shift memuat kode unik di lokasi itu, nama, jam mulai dan selesai, penanda melewati tengah malam, durasi istirahat, pengaturan **Toleransi keterlambatan**, dan status.
_Avoid_: Shift terjadwal, jadwal shift

**Kebutuhan personel**:
Jumlah petugas minimum yang disyaratkan pada satu lokasi operasional untuk satu layanan dan shift, dapat ditetapkan per pos atau area. Berbeda dari **Shift terjadwal**, yang menghitung penugasan, bukan jumlah slot yang harus diisi.

**Pemenuhan shift**:
Persentase kebutuhan personel dalam periode pemantauan yang telah terpenuhi di lokasi kerja.
_Avoid_: Persentase kehadiran karyawan aktif

**Kehadiran terhadap karyawan aktif**:
Persentase karyawan aktif yang tercatat hadir dari seluruh karyawan aktif dalam lingkup pemantauan.
_Avoid_: **Pemenuhan shift**

**Shift berjalan**:
Shift yang sudah dimulai dan belum berakhir menurut waktu setempat di lokasi kerja, termasuk shift yang melewati tengah malam.

**Pemenuhan shift berjalan**:
Persentase kebutuhan personel pada **shift berjalan** yang terisi oleh petugas yang hadir, termasuk pengganti. Izin yang disetujui tidak mengurangi kebutuhan lokasi.

**Kekurangan personel**:
Jumlah kebutuhan personel pada **shift berjalan** yang belum terisi. Petugas yang berizin dapat meninggalkan kebutuhan pengganti tanpa melakukan pelanggaran kehadiran.

**Peringatan operasional**:
Pemberitahuan tentang kondisi yang memerlukan tindak lanjut, seperti **Kekurangan personel**, patroli terlewat, atau pengajuan yang terlalu lama menunggu keputusan.

**Masalah operasional**:
Kondisi yang memerlukan penanggung jawab dan tindak lanjut hingga penyelesaiannya diverifikasi. Beberapa **Peringatan operasional** dapat merujuk pada satu masalah yang sama.

**Respons awal**:
Penerimaan tanggung jawab penanganan **Masalah operasional** oleh petugas yang berwenang.

**Eskalasi operasional**:
Penerusan **Peringatan operasional** kepada pihak yang berwenang untuk ditindaklanjuti. Eskalasi tidak memberikan persetujuan atas perubahan penugasan, sanksi, atau penggajian.

**Belum check-in**:
Status petugas yang belum memiliki catatan masuk untuk **shift berjalan**. Status ini belum menetapkan petugas sebagai alpa.

**Belum check-in melewati toleransi**:
Bagian dari **Belum check-in** yang sudah melampaui **Toleransi keterlambatan** pada **shift berjalan**, tanpa menetapkan petugas sebagai **Alpa**.

**Alpa**:
Ketidakhadiran tanpa izin yang disetujui setelah shift dan masa toleransi organisasi berakhir. Catatan berstatus **Menunggu Sinkronisasi** atau **Perlu tinjauan** belum dapat dinyatakan alpa.

**Pola rotasi**:
Urutan hari kerja dan libur yang berulang untuk menyusun **Shift terjadwal**.

**Pertukaran shift**:
Perubahan jadwal yang menukar dua penugasan setelah kedua petugas dan supervisor menyetujui serta revisi jadwal diterbitkan.

**Penggantian di tengah shift**:
Peralihan tugas kepada petugas lain setelah petugas semula mencatat kehadiran. Setiap petugas memiliki rentang kerja sendiri untuk memenuhi satu slot **Kebutuhan personel**.

**SOS**:
Permintaan bantuan darurat dari petugas di lokasi kerja. Status **Terkirim** berarti laporan sudah masuk ke sistem, **Diterima petugas** berarti operator telah mengonfirmasi laporan, dan **Ditangani** berarti bantuan sedang diproses.

**Penugasan darurat**:
Penugasan mendesak yang memerlukan keputusan pejabat piket berwenang. Baik **BKO pengganti** maupun **BKO tambahan** dapat bersifat darurat.

**BKO pengganti**:
Penugasan petugas lain untuk mengisi kebutuhan yang sudah ada ketika petugas semula berhalangan. Jumlah kebutuhan personel tetap.

**BKO tambahan**:
Penugasan untuk memenuhi kebutuhan baru di luar jumlah personel yang semula diperlukan.

**BKO lintas lokasi**:
Penugasan personel dari lokasi lain untuk **BKO pengganti** atau **BKO tambahan**. Kedua jenis penugasan dapat bersifat darurat, baik dalam satu lokasi maupun lintas lokasi.

**Buku mutasi digital**:
Catatan kegiatan, kejadian dan temuan di pos penjagaan yang diteruskan antarpersonel saat pergantian shift.

**Serah terima pos**:
Peralihan tanggung jawab penjagaan yang mencakup kondisi pos, inventaris, kejadian dan masalah terbuka serta konfirmasi petugas penerima.

**Pencapaian produktivitas Manpower**:
Persentase target individu atau tim yang terpenuhi berdasarkan hasil kerja yang telah diperiksa dan diterima dalam satuan dan periode yang sama.

**Pengaduan klien**:
Laporan **Klien** tentang masalah pelaksanaan **Kontrak layanan** yang memerlukan tindak lanjut dan verifikasi penyelesaian.

**Nilai performa lokasi**:
Nilai gabungan berskala 0–100 yang menggambarkan kinerja layanan di satu lokasi selama periode tertentu berdasarkan indikator berbobot. **Pemenuhan shift** merupakan salah satu komponennya.

**Rekap siap payroll**:
Rekap kehadiran dan komponen kerja yang telah direkonsiliasi untuk menjadi dasar penggajian dalam satu **Periode payroll**.

**Periode penagihan**:
Rentang waktu realisasi **Kontrak layanan** yang diperhitungkan dalam satu siklus penagihan kepada **Klien**.

**Lembur yang dapat ditagihkan**:
Bagian dari kerja lembur yang memenuhi ketentuan dan persetujuan dalam **Kontrak layanan** untuk dibebankan kepada **Klien**. Persetujuan lembur untuk penggajian saja tidak menetapkan hak penagihan.

**Periode payroll**:
Rentang tanggal kerja yang menjadi dasar rekap kehadiran, BKO, lembur, izin dan alpa untuk satu siklus penggajian.

## Absensi

**Sesi absensi**:
Izin sekali pakai yang diterbitkan untuk satu pengajuan masuk atau pulang yang menghasilkan satu **catatan absensi** pada satu **shift terjadwal**.
_Avoid_: Sesi login, kode absen

**Catatan absensi**:
Hasil pengajuan kehadiran petugas untuk satu **shift terjadwal** pada satu **tanggal bertugas**.
_Avoid_: Log absensi, transaksi absensi, Daftar Absensi Real-Time

**Lokasi operasional**:
Tempat kerja tempat petugas ditugaskan dan tempat **shift terjadwal** dilaksanakan; satu lokasi dapat memiliki beberapa kebutuhan personel.
_Avoid_: Site, kantor, cabang

**Tanggal bertugas**:
Tanggal mulai **shift terjadwal** atau penugasan menurut waktu **lokasi operasional**, termasuk untuk shift yang melewati tengah malam.
_Avoid_: Tanggal absen, tanggal hari ini

**Bukti kehadiran**:
Gambar dari kamera yang dikirimkan bersama pengajuan absensi atau pekerjaan kebersihan sebagai penunjang **catatan absensi** atau hasil pekerjaan.
_Avoid_: Foto wajah, bukti biometrik

**Watermark foto operasional**:
Keterangan permanen pada foto kegiatan yang memuat nama petugas, nama **Lokasi operasional** penugasan, koordinat perangkat, serta tanggal dan waktu setempat saat pemotretan.

**Salinan bukti lokal**:
Foto dengan **Watermark foto operasional** yang tetap tersedia di perangkat pribadi petugas setelah pengiriman sebagai pembanding saat pemeriksaan kegiatan.

**Nomor bukti**:
Identitas unik satu foto operasional sejak pemotretan yang menghubungkan **Salinan bukti lokal** dengan bukti yang diterima organisasi.

**Penerimaan bukti**:
Konfirmasi bahwa organisasi telah menerima bukti kegiatan petugas dan dapat memulihkannya bila terjadi gangguan. Bukti yang diterima masih dapat memerlukan pemeriksaan sebelum kehadiran disahkan.

**Validasi manual absensi**:
Pemeriksaan oleh pihak berwenang atas pengajuan petugas ketika **Catatan absensi** belum ditemukan setelah pengiriman atau gangguan menghalangi pengiriman **Kehadiran luring** hingga melewati batas waktu.

**Klarifikasi kehadiran**:
Pengajuan personel untuk meminta pemeriksaan atas ketidaksesuaian penugasan, bukti, atau hasil pencatatan kehadirannya.

**Koreksi kehadiran**:
Perubahan yang disetujui atas data kehadiran satu penugasan dengan mempertahankan **Catatan absensi** asli dan riwayat keputusan.

**Rekonsiliasi kehadiran**:
Pencocokan penugasan, **Catatan absensi**, izin, BKO, lembur, dan hasil pemeriksaan untuk menemukan selisih sebelum periode ditutup.

**Pengecualian absensi**:
Kondisi pada **catatan absensi** yang membuatnya tidak dapat dianggap sebagai kehadiran normal, baik karena petugas tidak diwajibkan hadir maupun karena bukti yang disyaratkan tidak terpenuhi.
_Avoid_: Error absensi, anomali absensi

**Perlu tinjauan**:
Keadaan **catatan absensi** yang menunggu keputusan dari petugas berwenang sebelum dianggap final.
_Avoid_: Perlu Review, menunggu persetujuan

## Klien & kontrak

**Klien**:
Perusahaan pelanggan di bawah tenant penyedia yang memperoleh layanan pada satu atau lebih **lokasi operasional**.
_Avoid_: Pelanggan, customer, site

**Perjanjian induk**:
Kesepakatan administratif yang mengelompokkan beberapa **Kontrak layanan** untuk satu **Klien**.

**Amandemen kontrak**:
Perubahan yang disepakati atas **Kontrak layanan** dan berlaku sejak tanggal efektif tertentu dengan mempertahankan ketentuan sebelumnya untuk periode terdahulu.

**Tingkat layanan yang disepakati (SLA)**:
Komitmen terukur dalam **Kontrak layanan** dengan indikator, target, cara pengukuran, periode dan pengecualian yang disepakati.

**Pemenuhan penugasan**:
Persentase penugasan yang memenuhi kriteria **Kontrak layanan** dari seluruh penugasan yang wajib dipenuhi dalam periode pengukuran.

**Pemenuhan durasi layanan**:
Persentase waktu layanan wajib yang terisi oleh petugas yang memenuhi syarat, dihitung per slot **Kebutuhan personel**. Waktu yang sama pada satu slot dihitung sekali meski petugas bertumpang tindih.

**Masa penyelesaian kontrak**:
Periode terbatas setelah **Kontrak layanan** berakhir untuk menyelesaikan kewajiban administratif terkait periode layanan yang telah berlalu.

**Kontrak layanan**:
Pemberian satu jenis layanan (Security, Cleaning, Manpower, atau **Driver**) kepada **Klien** pada satu **Lokasi operasional** untuk suatu rentang tanggal.
_Avoid_: Kontrak site, perjanjian klien

**Driver**:
Jenis layanan pengemudi untuk operasional perusahaan, pimpinan, atau penempatan di **Klien**.

**Penempatan Driver di klien**:
Penugasan tetap pengemudi khusus untuk satu **Klien** selama periode tertentu di satu atau beberapa **Lokasi operasional** yang tercakup dalam **Kontrak layanan** Driver.

**Driver cadangan**:
Pengemudi yang ditempatkan khusus untuk menggantikan pengemudi lain pada **Klien** yang sama.

**Mutasi Driver antar klien**:
Peralihan tetap pengemudi ke **Klien** lain setelah **Penempatan Driver di klien** sebelumnya berakhir.

**Kategori operasional Driver**:
Pengelompokan pengemudi dalam layanan **Driver** untuk pengaturan operasional dan laporan, seperti operasional, direksi, atau penempatan klien.

**Perjalanan**:
Satu kegiatan berkendara dalam layanan **Driver** dari titik keberangkatan hingga tujuan atau titik penghentian.

**Perjalanan aktif**:
**Perjalanan** yang sedang berlangsung, termasuk ketika pengemudi menunggu penumpang. **Order perjalanan** yang masih mengantre belum termasuk perjalanan aktif.

**Perjalanan terhenti**:
**Perjalanan** yang berakhir sebelum mencapai tujuan karena kendala operasional seperti kerusakan kendaraan.

**Periode kerja Driver**:
Rentang antara absen masuk dan absen pulang yang dapat mencakup nol atau lebih **Perjalanan**.

**Standby**:
Waktu dalam **Periode kerja Driver** ketika pengemudi siap bertugas di luar **Perjalanan** dan waktu istirahat.

**Waktu menunggu**:
Bagian dari **Perjalanan aktif** ketika pengemudi menunggu penumpang. Waktu ini termasuk jam kerja dan dihitung terpisah dari durasi mengemudi serta **Standby**.

**PIC klien**:
Perwakilan **Klien** yang menjalankan kewenangan tertentu dalam cakupan **Kontrak layanan**.

**PIC Utama**:
**PIC klien** yang mengawasi layanan dan memberikan persetujuan sesuai kontrak. Untuk Driver, kewenangannya mencakup konfirmasi atau penolakan pengajuan lembur serta pemberian **Order perjalanan** khusus pada mode lama.

**PIC Operasional**:
**PIC klien** yang memantau dan mengoordinasikan layanan. Pemberian **Order perjalanan** hanya berlaku pada mode lama Driver.

**Perjalanan spontan**:
**Perjalanan** berdasarkan instruksi langsung yang diterima pengemudi tanpa **Order perjalanan** di aplikasi.

**Order perjalanan**:
Instruksi dari supervisor atau **PIC klien** kepada pengemudi untuk melakukan **Perjalanan**.

**Izin kendaraan sementara**:
Persetujuan supervisor untuk menggunakan kendaraan pengganti pada **Klien** tertentu sampai **Periode kerja Driver** berakhir.

**Kendaraan sementara**:
Kendaraan yang dicatat pengemudi untuk **Perjalanan** dan belum diverifikasi admin sebagai kendaraan terdaftar.

**Supervisor penempatan**:
Penanggung jawab operasional pengemudi pada penempatan di **Lokasi operasional** atau **Klien** tertentu.

## Struktur organisasi

**Organisasi**:
Tenant yang memiliki **Divisi**, **Jabatan**, karyawan, dan **Lokasi operasional**; batas kepemilikan data struktur organisasi.
_Avoid_: Tenant

**Periode hubungan kerja**:
Rentang waktu karyawan bekerja untuk satu **Organisasi** sejak mulai bekerja hingga hubungan kerja berakhir. Karyawan yang kembali bekerja dapat memiliki beberapa periode dengan identitas yang sama.

**Penempatan utama**:
Penempatan yang menetapkan **Lokasi operasional** utama karyawan untuk periode tertentu. Seorang karyawan memiliki paling banyak satu penempatan utama aktif pada saat yang sama.

**Penempatan tambahan**:
Penempatan yang mengizinkan karyawan bertugas di lokasi lain selama periode tertentu tanpa memindahkan **Penempatan utama**.

**Mutasi permanen**:
Perubahan **Penempatan utama** karyawan mulai waktu efektif yang disetujui.

**Pelimpahan kewenangan**:
Pemberian sementara sebagian kewenangan kepada petugas lain untuk tindakan dan lingkup tertentu. Penerima tidak dapat melimpahkan kembali kewenangan tersebut.

**Divisi**:
Unit **Organisasi** yang mengelompokkan karyawan dalam struktur organisasi, terlepas dari jenis layanan atau **Lokasi operasional** tempat mereka bertugas.
_Avoid_: Departemen, layanan, bagian

**Jabatan**:
Gelar jabatan milik satu **Organisasi** yang dilekatkan pada karyawan dan dapat menjadi cakupan **Kebijakan absensi** bersama **Lokasi operasional**; bukan wewenang akses sistem dan bukan titik penugasan jaga di **Lokasi operasional**.
_Avoid_: Peran, pos jaga, role

## Laporan

**Cadangan database**:
Salinan keadaan database pada waktu tertentu yang dapat digunakan untuk pemulihan.

**Pemulihan database**:
Pengembalian data aktif ke keadaan yang tersimpan dalam **Cadangan database** yang dipilih.

**Cadangan foto operasional**:
Kumpulan salinan foto absensi, patroli, kebersihan atau temuan untuk arsip internal **Organisasi**, dikelompokkan menurut **Klien**, **Lokasi operasional** dan tanggal.

**Laporan**:
Keseluruhan tampilan untuk memantau, merekap, dan mengawasi kehadiran, penugasan, serta tata kelola dalam lingkup wewenang yang diberikan.
_Avoid_: Halaman laporan, dashboard laporan

**Monitoring Operasional**:
Mode **Laporan** untuk menelaah kondisi terkini, kondisi pada tanggal lampau, dan tren di **lokasi operasional**. Istilah **shift berjalan** hanya berlaku untuk kondisi terkini.
_Avoid_: **Rekap**, laporan langsung, Live Attendance

**Rekap**:
Mode **Laporan** yang mengagregasi data untuk satu rentang tanggal atau **Periode payroll** menurut pengelompokan tertentu.
_Avoid_: **Monitoring Operasional**, ringkasan harian

**Rekap kehadiran per personel**:
Ringkasan kehadiran satu personel selama periode tertentu beserta rincian setiap penugasan menurut **tanggal bertugas**.
_Avoid_: Laporan per akun, laporan per user

**Rekap kehadiran berfoto**:
**Rekap** yang menyertakan **Bukti kehadiran** masuk dan pulang per penugasan untuk satu **Klien** di satu **Lokasi operasional** selama periode tertentu. Cakupannya satu jenis layanan atau semua jenis layanan pada kombinasi klien dan lokasi tersebut.

**Draf rekap berfoto (DRAFT)**:
Versi sementara **Rekap kehadiran berfoto** untuk pemeriksaan sebelum penagihan.

**Rekap berfoto final (FINAL)**:
Versi resmi **Rekap kehadiran berfoto** untuk **Periode terkunci**. Koreksi setelah pengesahan menghasilkan **Revisi laporan**.

**Salinan ulang rekap berfoto**:
Terbitan kembali **Rekap berfoto final** dengan angka resmi dan nomor revisi yang sama. Kelengkapan **Bukti kehadiran** mengikuti ketersediaannya saat salinan dibuat.

**Tata kelola**:
Mode **Laporan** yang menyajikan agregasi status akses, retensi **Bukti kehadiran**, dan data biometrik untuk pengawasan privasi.
_Avoid_: Audit lapangan, pratinjau peran

**Total hadir**:
Jumlah kehadiran tepat waktu dan terlambat dalam cakupan **Rekap**.

**Tingkat kehadiran**:
Persentase kewajiban hadir yang dipenuhi, termasuk kehadiran terlambat.
_Avoid_: **Pemenuhan shift berjalan**, **Kehadiran terhadap karyawan aktif**

**Tingkat ketepatan waktu**:
Persentase kehadiran tepat waktu dari **Total hadir**.

**Kewajiban hadir**:
Penugasan yang wajib dipenuhi seorang petugas menurut jadwal aktual atau kalender kerja reguler, setelah memperhitungkan izin, sakit, dan cuti yang disetujui.

**Periode terbuka**:
Rentang pelaporan yang angkanya mengikuti koreksi yang telah disetujui.

**Periode terkunci**:
Rentang pelaporan dengan angka resmi yang telah disahkan. Perubahan memerlukan pembukaan kembali yang disetujui atau revisi resmi dengan riwayat perubahan.

**Kerja tambahan aktual**:
Durasi kerja yang tercatat melebihi batas kerja normal menurut pola kerja personel.

**Lembur yang memenuhi kebijakan**:
Bagian dari **Kerja tambahan aktual** yang memenuhi ketentuan lembur organisasi.

**Konfirmasi lembur Driver**:
Pernyataan **PIC Utama** bahwa pengajuan lembur pengemudi sesuai dengan pekerjaan untuk klien tersebut sebelum **Verifikasi lembur Driver**.

**Verifikasi lembur Driver**:
Pemeriksaan pengajuan lembur pengemudi oleh supervisor sebelum HR memutuskan durasi **Lembur disetujui**.

**Lembur disetujui**:
Durasi lembur yang disahkan oleh pemberi persetujuan berwenang.

**Revisi laporan**:
Versi resmi yang mencatat perubahan terhadap laporan yang sudah disahkan beserta riwayatnya.

## Kebersihan

**Area**:
Tempat yang dibersihkan di satu **lokasi operasional**, misalnya lobi atau pantry. Area dapat dikelompokkan berdasarkan lantai.
_Avoid_: Paket kerja

**Lantai**:
Pengelompokan **area** berdasarkan tingkat gedung di satu **lokasi operasional**.
_Avoid_: Lantai induk

**Checklist area**:
Daftar langkah pembersihan untuk satu **area**. Setiap area memiliki checklist sendiri.

**Penugasan area**:
Pembagian pekerjaan di satu **area** kepada satu atau beberapa petugas yang dijadwalkan pada shift yang sama. Petugas yang bekerja bersama berbagi satu **checklist area** dan progres.

**Inspeksi kebersihan**:
Pemeriksaan hasil pekerjaan setelah langkah wajib pada **checklist area** selesai. Pemeriksa dapat meminta perbaikan pada langkah tertentu.

### Akses web

**Pemulihan akses web**:
Proses memperoleh kembali akses ke dashboard atau portal klien ketika pengguna kehilangan faktor kedua. Proses ini terpisah dari **pemulihan akses perangkat** untuk kehadiran.

**Verifikasi ulang ekspor**:
Pemeriksaan kembali identitas pengguna portal klien sebelum mengekspor laporan sensitif yang sudah diizinkan untuknya.

### Perangkat untuk kehadiran

**Perangkat pribadi terdaftar**:
Instalasi aplikasi seluler yang disetujui untuk mencatat kehadiran satu personel dalam satu organisasi.
_Avoid_: Ponsel terdaftar, peramban tepercaya

**Perangkat bersama**:
Perangkat milik perusahaan yang mendapat izin khusus untuk digunakan oleh beberapa personel dalam pencatatan kehadiran.

**Pemindahan perangkat**:
Peralihan ke **perangkat pribadi terdaftar** yang baru dengan persetujuan personel melalui perangkat lama.

**Pemulihan akses perangkat**:
Proses memperoleh kembali akses saat personel tidak dapat menggunakan instalasi lama untuk menyetujui **pemindahan perangkat**.

**Penangguhan perangkat**:
Penghentian sementara akses dari **perangkat pribadi terdaftar** tanpa persetujuan otomatis untuk perangkat pengganti.

**Kehadiran luring**:
Pencatatan kehadiran saat koneksi terputus dengan izin yang diperoleh sebelumnya. Catatan ini menunggu pemeriksaan setelah sinkronisasi.

**Kehadiran darurat**:
Pengajuan kehadiran oleh supervisor untuk personel yang tidak dapat menggunakan perangkat terdaftar. Pengajuan memerlukan persetujuan pihak lain yang berwenang.

**Mode kios**:
Cara penggunaan **perangkat bersama** khusus untuk mencatat kehadiran bergantian di satu lokasi kerja yang disetujui tanpa mempertahankan sesi pribadi antarpetugas.

**Kebijakan absensi**:
Kumpulan aturan pencatatan kehadiran yang berlaku selama periode tertentu untuk satu organisasi, satu lokasi kerja, atau satu jabatan di lokasi kerja tertentu.

**Kebijakan absensi efektif**:
Gabungan aturan **Kebijakan absensi** yang berlaku bagi personel pada suatu penugasan. Setiap aturan mengikuti cakupan paling spesifik yang menetapkannya.

**Radius absensi**:
Jarak maksimum dari titik koordinat lokasi kerja yang masih dianggap berada di dalam area absensi.

**Pemeriksaan keaktifan wajah**:
Pemeriksaan untuk memastikan bahwa wajah yang ditampilkan berasal dari orang yang hadir saat pencatatan kehadiran.

**Toleransi keterlambatan**:
Batas waktu setelah awal shift saat personel masih dianggap tepat waktu. Jika batas terlewati, durasi keterlambatan dihitung sejak awal shift.

**Belum check-out**:
Status penugasan dengan catatan masuk yang belum memiliki catatan pulang setelah batas waktu pulang normal terlewati.

**Ambang minimum lembur**:
Durasi minimum **Kerja tambahan aktual** agar seluruh durasinya dapat diperhitungkan sebagai **Lembur yang memenuhi kebijakan**.

**Kebijakan dasar organisasi**:
**Kebijakan absensi** yang berlaku untuk seluruh organisasi dan menjadi sumber aturan yang diwarisi lokasi kerja dan jabatan.

**Versi kebijakan**:
Edisi bernomor dari satu **Kebijakan absensi** dengan kode yang sama dan masa berlaku tersendiri.

**Penghapusan kebijakan**:
Penghapusan permanen seri **Kebijakan absensi** yang seluruh **Versi kebijakan**-nya masih draf dan belum pernah berlaku, berbeda dari pengarsipan versi yang pernah berlaku.
_Avoid_: Nonaktifkan, hapus versi aktif

**Persetujuan kedua**:
Persetujuan atas perubahan kebijakan oleh administrator berwenang yang berbeda dari pengaju.

**Simulasi kebijakan**:
Pemeriksaan **Kebijakan absensi efektif** dan perkiraan hasil validasi untuk suatu penugasan tanpa membuat **Catatan absensi**.

**Kebijakan absensi darurat**:
**Kebijakan absensi** sementara untuk lokasi yang mengalami gangguan operasional.

**Kehadiran tanpa jadwal**:
Pengajuan kehadiran untuk pekerjaan yang belum memiliki **Shift terjadwal** saat personel datang bertugas.

**Perhitungan ulang historis**:
Penilaian kembali catatan kehadiran terdahulu dengan aturan kebijakan yang diubah secara surut.

**Izin luring**:
Izin sekali pakai yang diperoleh sebelum koneksi terputus agar personel dapat mengajukan bukti kehadiran dari **Perangkat pribadi terdaftar** saat tidak ada jaringan. Bukti tetap memerlukan peninjauan setelah diterima.

**Menunggu Sinkronisasi**:
Status penugasan dengan **Izin luring** yang masih berlaku ketika bukti kehadiran belum diterima.

**Status persetujuan**:
Tahap peninjauan pengajuan perubahan **Versi kebijakan**, terpisah dari masa berlaku versi tersebut.
