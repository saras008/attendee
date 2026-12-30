# Smart Attendance

Istilah operasional untuk pemantauan kehadiran dan penugasan di lokasi kerja.

## Language

**Shift terjadwal**:
Satu penugasan personel di lokasi kerja untuk rentang waktu tertentu. Dua penugasan pada hari yang sama dihitung sebagai dua shift.

**Template shift**:
Rancangan shift yang dapat dipakai ulang oleh seluruh **Lokasi operasional** dalam satu **Organisasi** untuk menyusun **Shift terjadwal**. Template shift memuat kode, nama, jam mulai dan selesai, penanda melewati tengah malam, durasi istirahat, pengaturan **Toleransi keterlambatan**, dan status; template bukan penugasan personel.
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

**Belum check-in**:
Status petugas yang belum memiliki catatan masuk untuk **shift berjalan**. Status ini belum menetapkan petugas sebagai alpa.

**Belum check-in melewati toleransi**:
Bagian dari **Belum check-in** yang sudah melampaui **Toleransi keterlambatan** pada **shift berjalan**, tanpa menetapkan petugas sebagai **Alpa**.

**Alpa**:
Ketidakhadiran tanpa izin yang disetujui setelah shift dan masa toleransi organisasi berakhir. Catatan berstatus **Menunggu Sinkronisasi** atau **Perlu tinjauan** belum dapat dinyatakan alpa.

**BKO pengganti**:
Penugasan petugas lain untuk mengisi kebutuhan yang sudah ada ketika petugas semula berhalangan. Jumlah kebutuhan personel tetap.

**BKO tambahan**:
Penugasan untuk memenuhi kebutuhan baru di luar jumlah personel yang semula diperlukan.

**BKO lintas lokasi**:
Penugasan personel dari lokasi lain untuk **BKO pengganti** atau **BKO tambahan**. Kedua jenis penugasan dapat bersifat darurat, baik dalam satu lokasi maupun lintas lokasi.

**Nilai performa lokasi**:
Nilai gabungan berskala 0–100 yang menggambarkan kinerja layanan di satu lokasi selama periode tertentu berdasarkan indikator berbobot. **Pemenuhan shift** merupakan salah satu komponennya.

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

**Kontrak layanan**:
Pemberian satu jenis layanan (security, cleaning, atau manpower) kepada **Klien** pada satu **lokasi operasional** untuk suatu rentang tanggal.
_Avoid_: Kontrak site, perjanjian klien

## Struktur organisasi

**Organisasi**:
Tenant yang memiliki **Divisi**, **Jabatan**, karyawan, dan **Lokasi operasional**; batas kepemilikan data struktur organisasi.
_Avoid_: Tenant

**Divisi**:
Unit **Organisasi** yang mengelompokkan karyawan dalam struktur organisasi, terlepas dari jenis layanan atau **Lokasi operasional** tempat mereka bertugas.
_Avoid_: Departemen, layanan, bagian

**Jabatan**:
Gelar jabatan milik satu **Organisasi** yang dilekatkan pada karyawan dan dapat menjadi cakupan **Kebijakan absensi** bersama **Lokasi operasional**; bukan wewenang akses sistem dan bukan titik penugasan jaga di **Lokasi operasional**.
_Avoid_: Peran, pos jaga, role

## Laporan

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

**Menunggu Sinkronisasi**:
Status penugasan dengan izin luring yang masih berlaku ketika bukti kehadiran belum diterima.

**Status persetujuan**:
Tahap peninjauan pengajuan perubahan **Versi kebijakan**, terpisah dari masa berlaku versi tersebut.
