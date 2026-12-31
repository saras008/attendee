# Spesifikasi implementasi Laporan

Keputusan Q1–Q39 untuk pengembangan web. Dokumen ini menjelaskan target produk dan urutan pekerjaan. Fitur yang direncanakan masih perlu diimplementasikan dan diuji. Definisi angka mengikuti [glosarium](../GLOSSARY.md), [ADR 0004](adr/0004-laporan-dan-kehadiran.md) dan [ADR 0005](adr/0005-akses-dan-periode-laporan.md).

## Struktur dan filter

Pertahankan bahasa visual dashboard. Susun halaman dari judul, pemilih mode yang diizinkan, filter, kartu KPI, grafik relevan hingga tabel detail dengan pencarian, pilihan kolom, ekspor sesuai izin dan paginasi. Kartu memuat nilai, konteks dan perubahan bila dapat dibandingkan.

Filter utama mencakup organisasi, lokasi operasional, lini layanan, periode dan jenis laporan. Filter lanjutan mencakup divisi, jabatan, shift, status kehadiran dan persetujuan, personel, klien serta kontrak. Tampilkan hanya opsi relevan sesuai organisasi, lokasi dan izin. Simpan filter di URL, tampilkan label yang bisa dihapus dan sediakan Reset filter. Ekspor mengikuti seluruh filter aktif.

## Monitoring Operasional

- Empat kartu interaktif membuka rincian sesuai izin. Tampilkan pemenuhan shift berjalan beserta jumlah terisi dan kebutuhan, kekurangan personel beserta jumlah lokasi terdampak, belum check-in dan perlu tinjauan. Untuk tanggal lampau gunakan label historis sesuai ADR 0004.
- Grafik garis menunjukkan tren pemenuhan 7, 14 atau 30 hari. Batang horizontal membandingkan kebutuhan dan realisasi per lokasi. Gunakan donat hanya untuk distribusi status yang saling lepas.
- Urutkan lokasi bermasalah terlebih dahulu. Kolom mencakup lokasi, layanan, kebutuhan, terisi, kurang, pemenuhan dan status. Ambang bawaan pemenuhan adalah Terpenuhi pada 100%, Perhatian mulai 90% hingga di bawah 100%, Kritis di bawah 90%, dan Belum tersedia bila dasar hitung tidak ada. Ambang dapat mengikuti kontrak atau kebijakan organisasi. Ambang ini terpisah dari nilai performa lokasi.
- Klik lokasi membuka panel samping, atau layar penuh di perangkat kecil. Tampilkan lokasi, layanan, shift, jam dan zona waktu, pemenuhan, kebutuhan, terisi dan kekurangan. Sediakan bagian Personel, Peringatan, Riwayat dan tautan laporan lengkap sesuai izin. Pertahankan filter dan posisi tabel saat panel ditutup.

## Rekap

Pemilih kategori dapat dicari. Tampilkan hanya kategori ADR 0004 yang tersedia dan diizinkan. Rekap Kehadiran menggunakan enam kartu responsif untuk kewajiban hadir, total hadir, terlambat, alpa, tingkat kehadiran dan tingkat ketepatan waktu. Jelaskan rumus persentase melalui ikon informasi. Sertakan izin, sakit, cuti dan perlu tinjauan dalam rincian.

Sediakan tabel ringkasan dan matriks bulanan. Ringkasan per personel memuat wajib, hadir, terlambat, izin, alpa dan persentase kehadiran. Matriks menempatkan personel di baris dan tanggal bertugas di kolom. Sel membuka detail semua shift tanggal tersebut. Legenda menggunakan H untuk hadir tepat waktu, T terlambat, I izin, S sakit, C cuti, A alpa, L libur dan P perlu tinjauan.

### Ekspor kehadiran per personel

Gunakan filter organisasi dan lokasi Rekap atau seluruh lokasi yang diizinkan. Dialog memiliki periode sendiri dan mencakup semua status agar kewajiban dan persentase dapat dihitung. Minggu dan bulan berjalan berakhir hari ini (WIB). Setiap rincian mencantumkan lokasi dan waktu setempat bila tersedia. Personel tanpa catatan tetap muncul. Tanggal tanpa penugasan atau catatan ditandai **Tidak ada jadwal**. Tampilkan — bila kewajiban nol.

Jalankan migrasi 0059_personnel_exports sebelum memperbarui API dan pekerja. Endpoint di bawah /reports/files/personnel menyediakan GET options, POST preview, POST export dan GET history. Antrean menyimpan pilihan personel dan lokasi saat diminta. Pekerja dan endpoint unduhan memeriksa kembali cakupan. Riwayat menampilkan hingga 100 permintaan pengguna. Berkas siap tersedia selama 24 jam.

Di Rekap, cari nama atau NIK lalu pilih satu, beberapa, atau semua personel dalam cakupan akses. Sediakan periode harian, mingguan (Senin–Minggu), bulanan dan rentang khusus. Buka pada bulan berjalan dan sediakan navigasi ke periode sebelumnya.

Sediakan Excel untuk analisis, PDF untuk dicetak dan CSV untuk pengolahan data. Rekap tiap personel mencakup nama, NIK, jabatan, lokasi, kewajiban hadir, total hadir, terlambat, izin, sakit, cuti, alpa dan tingkat kehadiran. Rincian memuat tanggal bertugas, shift, waktu masuk dan pulang, menit terlambat, durasi kerja, status serta informasi lembur sesuai izin. Ikuti ADR 0005 dan 0006 untuk perhitungan dan penugasan lintas tanggal.

Server memeriksa izin detail personal dan ekspor serta cakupan setiap personel. Catat setiap unduhan dalam audit. Ekspor operasional dapat diunduh langsung tanpa persetujuan penerbitan. Alur pengesahan dokumen resmi dan payroll tetap berlaku.

Tombol **Ekspor per Personel** di samping tombol ekspor Rekap membuka dialog pemilihan personel, periode dan format. Tampilkan pratinjau pilihan, rentang tanggal dan total kehadiran tanpa langkah konfirmasi tambahan. Unduh langsung hingga 92 hari. Gunakan antrean unduhan untuk 93–366 hari.

Excel menggabungkan ringkasan dan rincian pada lembar terpisah. CSV menggabungkan rincian dengan identitas personel. PDF A4 berlabel **Laporan Operasional** memuat nama organisasi, logo bila tersedia, identitas personel, ringkasan, rincian, waktu pembuatan, nomor halaman dan ruang tanda tangan opsional. Unduh satu PDF untuk satu personel atau ZIP berisi PDF terpisah untuk beberapa personel.

Pisahkan setiap shift dan gunakan tanggal mulai shift di lokasi, termasuk saat pulang keesokan hari. Bedakan Libur, Belum waktunya, Belum check-out dan Perlu tinjauan. Izin, sakit dan cuti yang telah disetujui mengurangi kewajiban hadir.

## Tata kelola

Hanya Super Admin melihat agregat akun aktif dan nonaktif, registrasi biometrik, retensi bukti, jumlah data mendekati batas retensi dan ringkasan penghapusan. Tautkan log audit sesuai izin. Jangan tampilkan biometrik mentah atau bukti pribadi.

## Pembaruan data

Semua mode menampilkan waktu pembaruan terakhir dan tombol muat ulang. Monitoring hari ini diperbarui setiap 30 detik tanpa menggeser tabel atau menutup detail. Monitoring historis diperbarui saat filter berubah, Rekap saat filter diterapkan, dan Tata kelola saat dibuka. Ketiganya juga mendukung pemuatan ulang manual.

## Rencana implementasi

Urutan empat tahap ini memperinci prioritas kategori di ADR 0004. Matriks peran, aturan kontrak, tanggal bertugas, penyebut KPI dan periode mengacu pada ADR 0005. Ketentuan beberapa shift mengikuti [ADR 0006](adr/0006-kehadiran-per-penugasan.md).

| Tahap | Hasil | Contoh verifikasi |
|---|---|---|
| 1 | Definisi KPI, filter, izin dan Monitoring | 80 tepat waktu dan 10 terlambat dari 100 kewajiban menghasilkan 90% kehadiran dan 88,9% ketepatan waktu. Uji data historis, tanpa dasar hitung dan batas kantor serta kontrak. |
| 2 | Rekap lengkap, matriks, grafik dan Excel | Cocokkan ringkasan, rincian, matriks dan Excel pada filter yang sama. Periksa kasus beberapa shift dan pergantian tanggal. |
| 3 | BKO, lembur, kategori layanan dan SLA | Pengganti tidak menambah target. Durasi aktual dan persetujuan dapat ditelusuri terpisah. |
| 4 | Penguncian, persetujuan, PDF resmi dan ekspor asinkron | Uji masalah pemblokir, revisi, pencabutan akses sebelum unduh dan penghapusan file kedaluwarsa. |

Setiap tahap memerlukan tes backend dan frontend, pengujian pembatasan akses dan verifikasi angka sebelum dilanjutkan. Dukungan beberapa shift memerlukan pekerjaan lintas modul tersendiri. Rincian migrasi dan waktu aktivasi belum diputuskan.

## Isi laporan

- Kehadiran menyediakan NIK, nama, jabatan, divisi, organisasi, klien, lokasi, layanan, tanggal bertugas, shift, jadwal masuk dan pulang, waktu aktual, durasi kerja, menit terlambat dan pulang awal, status kehadiran, verifikasi, koreksi, persetujuan, lembur, BKO dan keterangan. Tampilkan kolom utama terlebih dahulu. Simpan pilihan kolom tambahan sesuai izin.
- Kedisiplinan memisahkan personel unik dari jumlah kejadian. Tampilkan menit keterlambatan total dan rata-rata per kejadian terlambat, kejadian pulang awal dan personel yang berulang kali terlambat menurut ambang organisasi. Contoh 315 menit dibagi 27 kejadian menghasilkan 11,7 menit.
- Lembur memisahkan menit kerja tambahan aktual, yang memenuhi kebijakan, diajukan, disetujui dan masuk rekap payroll. Tampilkan status dan pemberi persetujuan. Proses payroll berwenang menghitung nominal pembayaran.
- BKO membedakan pengganti dan tambahan. Lintas lokasi merupakan atribut keduanya. Catat lokasi asal dan tujuan, petugas yang digantikan bila ada, alasan, periode, jam aktual dan status persetujuan.
- Security mencakup pemenuhan pos, patroli, checkpoint, insiden, SOS dan penggantian. Cleaning mencakup pemenuhan area, penyelesaian pekerjaan, checklist, inspeksi, temuan dan pekerjaan ulang. Manpower mencakup pemenuhan, kehadiran, kedisiplinan, produktivitas bila tersedia, lembur dan pergantian personel. Tandai indikator tanpa sumber tepercaya sebagai belum tersedia.

## Ekspor dan penerbitan

Excel memuat lembar Ringkasan, Rekap Personel, Matriks Kehadiran, Detail Kehadiran, Keterlambatan, Lembur, Izin dan Ketidakhadiran, serta Keterangan dan Definisi KPI sesuai izin. Sertakan identitas organisasi, periode dan filter. Gunakan tipe tanggal dan angka, filter otomatis, judul kolom tetap terlihat dan lebar proporsional. Perlakukan teks masukan sebagai data agar tidak dijalankan sebagai rumus.

PDF resmi mencantumkan identitas dan logo organisasi, judul, periode, klien, lokasi dan layanan yang relevan, nomor dokumen, revisi, status, ringkasan KPI, grafik, tabel, catatan, bagian pengesahan, waktu penerbitan dan nomor halaman. Tandai dokumen yang belum disahkan dengan DRAF.

Permintaan langsung dibatasi 92 hari. Ekspor besar diproses di latar belakang dan dapat dilacak melalui riwayat permintaan, pemrosesan, kesiapan dan kedaluwarsa. Periksa kembali hak akses saat unduh. Audit permintaan dan unduhan serta hapus file sementara setelah kedaluwarsa.

## Finalisasi laporan resmi dan payroll

Alur dimulai dari draf, validasi, pengajuan, pemeriksaan, persetujuan, penguncian hingga penerbitan. Kembalikan laporan untuk perbaikan bila diperlukan. Laporan operasional harian tetap tersedia tanpa persetujuan penerbitan.

Supervisor atau Korlap memeriksa kondisi lapangan. Office Admin memvalidasi lokasi. HR Admin memfinalisasi kehadiran dan payroll. Super Admin mengelola otorisasi serta pembukaan kembali. Auditor meninjau riwayat.

- Blokir penguncian bila ada check-in tanpa check-out yang belum diselesaikan, absensi perlu tinjauan, jadwal tumpang tindih, koreksi tertunda atau dasar jadwal yang tidak jelas dan memengaruhi perhitungan.
- Untuk payroll terkait, blokir juga bila pengajuan lembur belum diputuskan atau BKO belum dikonfirmasi.
- Keterlambatan tinggi dan pemenuhan di bawah target memicu peringatan. Tautkan setiap masalah ke sumber yang diizinkan.

## Keputusan teknis Q40–Q48

Backend memusatkan perhitungan, agregasi dan pemeriksaan akses untuk seluruh tampilan dan ekspor. Pisahkan izin reports.read, reports.export, reports.personal_detail, reports.payroll, reports.approve, reports.lock, reports.reopen dan reports.governance. Batasi Squad Leader pada ringkasan tim dan klien pada agregat kontrak kecuali ada izin data individual. Pertahankan versi dokumen resmi sebelumnya bersama alasan revisi, waktu, pembuat, pemeriksa dan pemberi persetujuan.

Migrasi beberapa shift dimulai dari identitas penugasan, pemetaan data lama dan penandaan kasus ambigu tanpa penghapusan. Perbarui validasi dan uji web serta mobile sebelum aktivasi. Tahap 1 berfokus pada fondasi dan Monitoring. Aktivasi beberapa shift masuk tahap 3. Perubahan produksi dan deployment memerlukan persetujuan terpisah.

Pertahankan kebijakan yang ada. Nilai bawaan organisasi bila belum diatur adalah toleransi alpa 60 menit setelah akhir shift, keterlambatan berulang 3 kejadian dalam 30 hari, batas kritis di bawah 90%, payroll bulan kalender dan masa unduh 24 jam. Ikuti zona waktu lokasi serta kebijakan keterlambatan dan lembur yang berlaku.

Target p95 dengan data sintetis adalah 2 detik untuk Monitoring, detail dan penerimaan permintaan ekspor besar serta 3 detik untuk Rekap bulanan. Gunakan paginasi dan pengurutan backend, indeks sesuai pola akses, detail sesuai permintaan, proses latar belakang dan pemisahan cache menurut akses.

Pertahankan komponen dashboard, bahasa dan format Indonesia, tampilan responsif, status memuat, kosong, gagal dan tanpa akses, serta penanda selain warna. Uji unit, integrasi terisolasi, peran, organisasi, lokasi, konsistensi angka dan ekspor, shift malam, pergantian tanggal, data kosong dan gagal, regresi, TypeScript, lint, build produksi dan browser. Catat batas verifikasi.

## Implementasi Rekap Tahap 2

Rekap menampilkan agregat untuk cakupan pengguna. Bila izin reports.personal_detail tersedia, aplikasi meminta include_detail=true pada GET /reports/attendance untuk menampilkan Personel, Matriks, Detail dan Kedisiplinan. Pencarian nama atau NIK, bulan matriks dan kolom pilihan hanya berlaku di layar. Filter tanggal, organisasi, lokasi dan status berlaku pada data serta unduhan. Status terpilih membatasi rincian pada catatan yang cocok dan meniadakan persentase berbasis jadwal.

GET /reports/attendance/export?format=xlsx memakai izin reports.export, batas 92 hari dan pemeriksaan cakupan yang sama. CSV tetap menjadi format bawaan. Excel menyertakan Ringkasan, Agregat dan Definisi KPI. Enam lembar tambahan tersedia dengan izin data personal. Nilai waktu menggunakan waktu setempat lokasi, sedangkan waktu pembuatan file menggunakan UTC.

Satu tanggal dapat memuat beberapa entri. Libur resmi atau OFF dicatat sebagai L bila tersedia dari jadwal, sedangkan tanda — berarti tanpa data. Keterlambatan berulang berarti setidaknya tiga kejadian dalam jendela 30 hari di dalam periode terpilih.

## Tahap 3

Gunakan roster untuk memasukkan beberapa penugasan pada tanggal yang sama. Matriks jadwal harian tetap menyimpan satu templat utama. Jam tugas boleh berurutan, tetapi tidak tumpang tindih. Selesaikan absen pulang sebelum memulai penugasan berikutnya. API memilih penugasan aktif atau satu penugasan yang mulai dalam dua jam. Tanggal bertugas mengikuti roster untuk shift lintas tengah malam. Lokasi tujuan tetap memerlukan akses petugas.

Migrasi 0057_report_assignments mempertahankan tautan yang konsisten dan mencocokkan catatan lama bila kandidatnya unik di kedua arah. Periksa entri bertanda Tinjau penugasan pada Detail sebelum menggunakannya. Rollback ditolak jika ada pengajuan lembur atau beberapa absensi aktif dalam sehari.

Pada Rekap, Lembur menampilkan menit tambahan aktual, menit menurut kebijakan dan keputusan terpisah. Pengguna internal dengan akses detail dan hak tulis dapat mengajukan. HR atau Super Admin yang berbeda dari pengaju dan petugas dapat menyetujui sebagian atau menolak. Hanya pemilik izin reports.payroll menerima menit rekap payroll. Excel mengikuti batasan data yang sama. Nominal pembayaran diproses terpisah.

BKO pengganti menggantikan satu penugasan asal dengan pos dan jam identik yang belum dimulai. BKO tambahan menaikkan jumlah tugas. Lokasi asal tersimpan saat pembuatan BKO baru. HR atau Super Admin selain pembuat dapat mengonfirmasi BKO. Persetujuan absensi dicatat terpisah.

Layanan & SLA dan BKO menggunakan GET /reports/operations untuk rentang maksimal 92 hari, organisasi dan lokasi terpilih. Keduanya mencakup semua status kehadiran. Ekspor Excel dan CSV tetap mengikuti filter kehadiran. Klien hanya melihat agregat dalam periode dan layanan kontrak aktif.

Pemenuhan menghitung penugasan dengan kehadiran terverifikasi dibagi semua tugas roster yang berlaku, termasuk yang belum dimulai pada hari terakhir. Target SLA kontraktual dan produktivitas Manpower belum memiliki sumber terverifikasi. Patroli dan scan mengikuti tautan roster, SOS mengikuti waktu tugas. Cleaning menghitung tugas area aktif, aktivitas checklist, inspeksi, temuan dan keputusan pekerjaan ulang. Penyelesaian mensyaratkan checklist wajib terbaru dan penerimaan jika perlu inspeksi.

## Tahap 4

Di Laporan → Rekap, pilih satu lokasi lalu buka **Dokumen resmi & unduhan**. Isi periode dokumen secara terpisah bila berbeda dari filter rekap. Dokumen selalu mencakup seluruh status di lokasi yang dipilih. Jenis kehadiran dan payroll mempunyai riwayat sendiri. Periode aktif sesama jenis di lokasi yang sama tidak boleh tumpang tindih.

1. Office Admin, HR Admin atau Super Admin membuat dan memvalidasi draf, lalu mengajukan. Untuk dokumen payroll hanya HR Admin dan Super Admin yang berwenang.
2. Supervisor atau Korlap dengan akses lokasi dapat memeriksa dokumen kehadiran. Pengelola lokasi dan HR juga dapat memeriksa. Pemeriksa dan pemberi persetujuan harus berbeda. Pengembalian membutuhkan alasan. Draf yang salah periode dapat dibatalkan.
3. HR Admin atau Super Admin menyetujui, mengunci lalu menerbitkan. Saat menyetujui dan mengunci, sistem memeriksa ulang masalah dan membandingkan data dengan versi tervalidasi. Bila berubah, kembalikan untuk divalidasi ulang. Dokumen yang belum terbit bertanda DRAF.
4. Penguncian menyimpan nilai rekap dan rincian. Persetujuan koreksi absensi memerlukan periode terbuka. Periode payroll yang terkunci juga menahan keputusan lembur dan konfirmasi BKO terkait. Rekap harian tetap berjalan. Super Admin dapat membuka revisi dengan alasan. Versi sebelumnya menjadi arsip. Auditor dapat memeriksa riwayat kehadiran dalam cakupannya.

### Berkas dan operasi

- API /reports/editions mengelola dokumen dan pemeriksaan. /reports/files menerima permintaan, menampilkan 100 permintaan terbaru pengguna per lokasi dan melayani unduhan. Dokumen maksimal 92 hari. Ekspor operasional melalui antrean dibatasi 366 hari per permintaan. Excel menyertakan data personal sesuai izin, CSV berisi agregat harian.
- Pekerja latar API mengambil permintaan di PostgreSQL dengan kunci baris. Pekerjaan yang terputus dapat diambil ulang setelah 30 menit. Hak diperiksa saat permintaan, pemrosesan, dan pengunduhan. Berkas hanya untuk pemohon. Setelah 24 jam sejak siap, unduhan ditolak dan pekerja membersihkan isi serta daftar personel sementara. Riwayat permintaan dan versi resmi dipertahankan.
- Pasang dependensi requirements.txt dan migrasi 0058_report_editions pada lingkungan target sebelum menjalankan versi baru. Rollback disetop bila riwayat masih ada. Pastikan pekerja aktif untuk pemrosesan dan pembersihan berkala.
- PDF menggunakan logo PNG lokal organisasi pada app/phase6/logos/<UUID organisasi>.png. Bila tidak tersedia, gunakan inisial organisasi. Pengesahan menampilkan identitas akun dan waktu tindakan dalam WIB. Penerbitan menyimpan versi internal dan tidak mengirim dokumen kepada pihak lain.


Lihat [Rekap kehadiran berfoto](rekap-berfoto.md) untuk pengaturan kontrak, worker, verifikasi FINAL dan retensi.
