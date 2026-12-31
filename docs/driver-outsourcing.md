# Driver outsourcing · spesifikasi bisnis yang disepakati

[Keputusan arsitektur](adr/0023-driver-outsourcing.md) · [Audit dan penerimaan](driver-rollout.md)
Dokumen ini menjelaskan target produk. Status implementasi dilacak terpisah.

## Penempatan dan kapasitas

HR membuka posisi berdasarkan permintaan kontrak per klien, lokasi dan periode.
Saat merekrut tentukan posisi, klien, jadwal, supervisor dan tanggal mulai.
Gunakan master karyawan bersama. Kategori awal Direksi, Operasional, Antar-Jemput,
Logistik dan Lainnya dapat dikelola HR. Migrasi Manpower secara individu atau
massal mempertahankan nomor karyawan, akun, masa kerja, biometrik serta sejarah.
Validasi SIM dan penempatan, tampilkan dampak dan minta konfirmasi HR.

Satu klien aktif per driver. Beberapa cabang hanya jika tercakup kontrak.
Status penempatan meliputi belum ditempatkan, aktif, menunggu mutasi dan berakhir.
Tanpa penempatan tidak ada absensi Driver internal. Mutasi permanen oleh HR
menunggu sesi lama selesai. BKO sementara hanya dalam klien yang sama, sesuai
kualifikasi, lokasi, jam istirahat dan jadwal. Supervisor menetapkan, PIC
diberi tahu atau menyetujui dahulu sesuai kontrak. Tidak ada tenaga cadangan.
Jika tidak ada kandidat, laporkan kekurangan. Jangan menggandakan orang pada rekap.

Pisahkan kebutuhan, posisi terisi, terjadwal, hadir, butuh pengganti dan kosong.
Cuti/sakit mempertahankan posisi. Contoh 10 posisi, 9 terisi dan 1 sakit
menghasilkan 1 kosong dan 8 hadir bila seluruh sisanya hadir. Pengunduran diri
yang disahkan HR menandai posisi akan kosong hingga tanggal efektif. Lanjutkan
rekrutmen, administrasi akhir lalu cabut akses pada waktunya. Berakhirnya
kontrak klien tidak memberhentikan karyawan. Ingatkan HR H-60/30/14/7,
tinjau perpanjangan, mutasi atau akhir penempatan. Pantau perjanjian kerja
karyawan secara independen. Setelah berakhir, masa penyelesaian bawaan 30 hari
dapat diatur HR untuk konfirmasi lembur dan rekap terakhir serta unduhan periode
lama saja. Tutup akses sesudahnya.

## Kewenangan dan privasi

| Pelaku | Tindakan dan batas |
| --- | --- |
| Super Admin | Mengaktifkan layanan per organisasi dan mengawasi migrasi |
| HR organisasi | Menetapkan kebijakan, kontrak, PIC, delegasi bertanggal, penempatan, mutasi, kualifikasi, keputusan akhir dan koreksi resmi |
| Supervisor | Memantau tim per klien dan lokasi, mengatur jadwal dan BKO, memeriksa anomali, izin dan lembur |
| Driver | Melihat dan mencatat data sendiri, mengajukan lembur, koreksi, izin, pembaruan SIM dan klarifikasi |
| Viewer | Membaca jadwal, kehadiran, durasi, kelayakan dan laporan yang diizinkan dalam kontrak sendiri |
| PIC Operasional | Hak Viewer ditambah permintaan perubahan jadwal, pengganti dan pengaduan |
| PIC Utama | Hak Operasional ditambah konfirmasi lembur dan timesheet |

Cabut akses PIC lama. Catat pelaku delegasi dan penerima keputusan.
Alamat gedung sama tidak memberikan hak lintas klien. Jangan tampilkan gaji,
koordinat presisi, biometrik, dokumen pribadi, diagnosis atau catatan HR kepada
klien. Driver tidak melihat nilai komersial. GPS dan wajah saat masuk/pulang.
SOS mengirim koordinat yang tersedia dan status pengiriman aktual. Tanpa
pelacakan latar belakang maupun GPS pada tombol aktivitas.

## Hari kerja dan pengecualian

1. Absen masuk membuka standby. Mode sederhana hanya mencatat kehadiran dan
   istirahat. Mode aktivitas menambahkan Mulai Bertugas dan Selesai Bertugas.
   Tidak perlu order. Jika lupa selesai, tawarkan sekarang atau waktu sebelumnya
   dengan riwayat pemeriksaan. Jangan menghalangi pulang karena lupa tombol.
2. Standby dan menunggu instruksi termasuk kerja. Hanya waktu bebas tugas
   yang dikurangi. Istirahat manual untuk fleksibel secara bawaan atau otomatis
   bila benar diberikan, dengan koreksi. Sesi 06–09 dan 16–20 dengan jeda bebas
   menghasilkan 7 jam. Jika wajib siap selama jeda, waktu itu juga dihitung.
3. Lewat tengah malam tetap tanggal mulai. Dinas luar kota ditandai terpisah,
   absen setiap hari kerja dari lokasi aktual. Tidur bebas tugas dikecualikan.
   Tunjangan makan, saku, menginap dan penggantian biaya dapat dinonaktifkan,
   dibayar klien, organisasi atau organisasi lalu ditagihkan kembali.
4. Shift tetap menghitung kandidat sebelum dan sesudah jadwal. Masuk 06.30,
   jadwal 08–17 dan pulang 20.15 menghasilkan 285 menit sebelum koreksi.
   Fleksibel memakai jam kerja bersih dan ambang normal. Hari libur memerlukan
   alasan, notifikasi, konfirmasi PIC dan tinjauan HR. Jangan menggeser jadwal
   berjalan untuk menghapus lembur. Simpan aktual, diajukan dan disetujui.
5. Driver mengonfirmasi dan memberi alasan, PIC Utama mengonfirmasi atau
   mengembalikan, supervisor memverifikasi, HR berbeda memutuskan. Ingatkan
   PIC setelah 24 jam, eskalasi 48 jam. Saat cutoff, HR meninjau bukti jika
   masih tertunda. Perselisihan tagihan ditangani terpisah dari hak pekerja.
6. Offline mengikuti izin perangkat, penyimpanan terenkripsi, sinkronisasi
   otomatis, status terlihat dan pemeriksaan server. Keputusan memerlukan
   koneksi. Jangan menetapkan alpa bila bukti masih menunggu sinkronisasi.
7. SIM diverifikasi HR sesuai posisi. Driver dapat mengirim pembaruan. Ingatkan
   H-30/14/7 dan saat habis. Izinkan hadir walau SIM tidak layak, cegah tugas
   mengemudi juga untuk mode sederhana. Peringatan durasi, jeda, hari beruntun,
   lembur dan lupa pulang memicu pemeriksaan tanpa menghilangkan kehadiran.
8. Cuti melalui supervisor, koordinasi klien dan keputusan HR. Sakit dapat
   dilaporkan segera, bukti menyusul. Beri tahu PIC soal ketidakhadiran dan
   periksa kebutuhan pengganti. Terlambat dapat diklarifikasi tanpa mengubah
   waktu. Pengingat usulan 15 menit kepada driver, 30 kepada supervisor,
   60 kepada HR dan PIC, akhir shift menunggu verifikasi.

## Kebijakan dan layar

Wariskan per aturan dari organisasi, layanan, kontrak, lokasi, jabatan di
lokasi hingga penugasan khusus. Lindungi batas keamanan, tampilkan sumber
dan pratinjau konflik sebelum berlaku. Template Direksi fleksibel GPS bebas,
Operasional reguler, Antar-Jemput beberapa sesi, Logistik shift, dan Kustom.
Salin template saat konfigurasi. Perubahan template tidak menimpa kontrak aktif.
Atur radius atau GPS bebas, pola, istirahat, aktivitas, BKO, dinas, evaluasi,
lembur dan peringatan di satu pusat kebijakan. Administrasi menautkan ke sana.

Web memakai Dashboard, Penempatan, Penjadwalan, Aktivitas, Administrasi dan
Laporan. Gabungkan monitoring dan peringatan di Dashboard. Mobile memakai
Beranda, Jadwal, Pengajuan dan Saya dengan satu tindakan utama sesuai status.
Dashboard manajemen membedakan pemenuhan posisi dan kehadiran, keterlambatan,
kebutuhan pengganti, dokumen kedaluwarsa, pengaduan dan keputusan tertunda.

## Tinjauan saat cutoff

Sejak tanggal cutoff kontrak atau akhir kontrak, HR dapat membuka **Monitoring
Driver → Lembur** untuk meninjau pengajuan yang masih menunggu PIC. HR memeriksa
waktu masuk dan pulang serta alasan pengajuan, lalu mencatat bukti dan hasil
pemeriksaan. Aksi `cutoff_review` mempertahankan menit pengajuan dan menyimpan
riwayat pemeriksa. Supervisor kontrak asal tetap harus memverifikasi sebelum
HR yang berbeda dari verifikator mengambil keputusan akhir.

## Rekap dan kualitas

Timesheet per kontrak dan periode memuat rincian harian, jadwal, hadir, sakit,
izin, cuti, alpa terverifikasi, lembur, BKO dan koreksi. Draft → supervisor →
HR → PIC Utama → terkunci. Kembalikan rincian dengan alasan. Revisi membuat
versi baru. Jangan hitung ganda. Cutoff tagihan mengikuti kontrak, payroll
mengikuti organisasi. Ekspor PDF/Excel. Estimasi jasa dan rekonsiliasi saja,
tanpa faktur, pajak atau piutang. Filter periode, klien, lokasi, supervisor
dan driver sesuai akses. Laporan mencakup durasi, keterlambatan, dinas, BKO,
turnover, SIM, kontrak, kelelahan, kualitas, tunjangan dan administrasi.

Bobot awal kehadiran 30, ketepatan 20, administrasi 10, klien 25, SOP 15.
Kecualikan penilaian yang absen dari penyebut. Cuti sah, standby dan perubahan
terverifikasi tidak merugikan nilai. Aspek PIC meliputi disiplin, kesopanan,
kerapian, mengemudi, instruksi dan kerahasiaan. Tinjau sebelum driver melihat
hasil dan memberi klarifikasi. Pengaduan memiliki referensi, urgensi, pemilik,
bukti dan riwayat. Pemeriksaan, klarifikasi, keputusan HR, pemberitahuan dan
penutupan mendahului pembinaan, pelatihan, peringatan atau mutasi resmi.
Tidak ada sanksi otomatis atau pemutusan hubungan kerja oleh PIC.

## Validasi BKO dan ringkasan Viewer

Kebijakan kontrak menerima `bko_rest_minutes` (1–1440 menit). Nilai bawaan
untuk kontrak baru dan kontrak lama tanpa pengaturan adalah 480 menit (8 jam). Jika pembaruan kebijakan tidak
menyertakan kolom ini, server mempertahankan nilai sebelumnya. Jeda berlaku
sebelum dan sesudah BKO, termasuk untuk shift lintas tengah malam dan lokasi.
Server memeriksa roster dan jadwal harian saat pengajuan dan penetapan.

Untuk Driver outsourcing, `GET /api/v1/driver/portal` menampilkan jadwal
hari ini dalam `schedule` (daftar `start` dan `end`), `work_minutes`,
`duty_minutes`, `standby_minutes` dan `eligible_to_drive` untuk setiap
penempatan yang dapat dilihat. Jadwal roster diutamakan atas matriks yang
sudah terbit. Kelayakan mengemudi menunjukkan kesesuaian SIM dengan kontrak,
tanpa membuka salinan SIM atau nomor dokumen.
