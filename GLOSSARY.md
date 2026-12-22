# Smart Attendance

Istilah operasional untuk pemantauan kehadiran dan penugasan di lokasi kerja.

## Language

**Shift terjadwal**:
Satu penugasan personel di lokasi kerja untuk rentang waktu tertentu. Dua penugasan pada hari yang sama dihitung sebagai dua shift.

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
_Avoid_: Log absensi, transaksi absensi

**Lokasi operasional**:
Tempat kerja tempat petugas ditugaskan dan tempat **shift terjadwal** dilaksanakan; satu lokasi dapat memiliki beberapa kebutuhan personel.
_Avoid_: Site, kantor, cabang

**Tanggal bertugas**:
Tanggal kalender setempat di **lokasi operasional** yang menjadi milik **shift terjadwal** atau penugasan, yang dapat berbeda dari tanggal pengajuan ketika shift melewati tengah malam.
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
