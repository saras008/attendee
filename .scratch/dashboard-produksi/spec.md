# Kesiapan produksi web dashboard

## Keputusan putaran 1

- Audit seluruh menu, alur bisnis, integrasi backend dan kesiapan produksi, dimulai dari Ringkasan.
- Sesuaikan informasi dan tindakan untuk Super Admin, Direktur, Manajer Operasional, HRD, Supervisor, Finance dan Klien. Profil ini menggambarkan kebutuhan pengguna. Backend menentukan kewenangan dan lingkup data.
- Sasaran uji awal mencakup 10.000 karyawan, 500 lokasi, 100 klien, 200 pengguna dashboard bersamaan dan 1.000 transaksi absensi dalam 5 menit. Kapasitas aktual belum terverifikasi.
- Cakupan layanan meliputi security, cleaning service, driver dan outsourcing tenaga kerja umum dengan administrasi bersama.
- Deteksi dan eskalasi otomatis mencakup kekurangan personel, keterlambatan, patroli terlewat dan pengajuan yang terlalu lama. Keputusan terkait penggajian, sanksi dan perubahan penugasan tetap memerlukan persetujuan pihak berwenang.
- Urutan pelaksanaan dimulai dengan audit fitur, lalu keamanan, integritas data dan stabilitas, penyempurnaan alur operasional, UI/UX per peran, uji beban, kegagalan dan pemulihan, uji coba terbatas, lalu peluncuran penuh.

## Acuan Ringkasan

Ikuti [ADR 0002](../../docs/adr/0002-denominator-pemenuhan-shift-berjalan.md) untuk pemenuhan shift berjalan. Kriteria kelulusan teknis mengikuti Q200 pada putaran 9.

## Keputusan putaran 2 — Ringkasan

### Tampilan dan tindakan (Q7–Q9, Q12, Q17)

Urutan awal mengikuti peran pengguna. Tampilkan filter organisasi, layanan, lokasi dan tanggal, lalu darurat aktif, indikator, masalah yang perlu tindakan, pemenuhan per lokasi, peta, tren, antrean persetujuan dan aktivitas terbaru.

Delapan indikator membuka rincian sesuai filter dan kewenangan pengguna. Indikator mencakup pemenuhan shift berjalan, kebutuhan personel, personel hadir yang mengisi kebutuhan, kekurangan personel, belum check-in melewati toleransi, absensi perlu tinjauan, lokasi bermasalah dan insiden darurat aktif.

Peta mengelompokkan penanda lokasi kerja tanpa pelacakan pribadi terus-menerus. Hijau berarti terpenuhi, kuning perlu perhatian, merah kekurangan atau insiden kritis, putih tanpa shift berjalan dan hitam data tidak tersedia.

Tampilkan indikator layanan aktif setelah integrasi sumber data tersedia sesuai [ADR 0013](../../docs/adr/0013-kontrak-tampilan-kehadiran-dan-shift.md).

| Layanan | Indikator |
|---|---|
| Security | Pos kosong, patroli terlewat, SOS, insiden |
| Cleaning | Tugas selesai, terlambat, gagal inspeksi |
| Driver | Mode lama mengikuti indikator perjalanan dan kendaraan. Untuk outsourcing gunakan indikator Q97 di bawah. |
| Manpower | Pemenuhan shift, ketidakhadiran, kebutuhan pengganti |

Sediakan akses langsung untuk mencari pengganti, mengajukan BKO, membuka rincian kehadiran, memeriksa bukti, memproses izin, menunjuk penanggung jawab, menindaklanjuti patroli terlewat, menangani SOS dan mengunduh laporan sesuai filter. Backend memvalidasi tindakan, kewenangan dan lingkup serta mencatat audit.

### Pembaruan dan gangguan (Q10–Q11)

Target pembaruan yang harus diuji saat berbeban mengikuti [ADR 0029](../../docs/adr/0029-pembaruan-ringkasan.md). SOS dan keadaan darurat maksimal 5 detik, kehadiran, kekurangan personel dan patroli 30 detik, cleaning serta pengajuan dan persetujuan 60 detik, tren 5 menit.

Tampilkan waktu pembaruan per bagian. Pertahankan data terakhir dalam lingkup yang sama, tandai data tertinggal dan beri peringatan setelah dua siklus gagal. Kegagalan tanpa data harus terlihat sebagai data tidak tersedia. Validasi ulang sebelum tindakan penting.

### Penanganan dan eskalasi (Q13–Q16)

| Prioritas | Contoh | Target respons awal bawaan |
|---|---|---|
| Kritis | SOS, pos keamanan kritis kosong | Segera, maksimal 5 menit |
| Tinggi | Kekurangan personel, patroli terlewat | 15 menit |
| Sedang | Absensi perlu tinjauan | 2 jam |
| Informasi | Pengingat jadwal dan administrasi | 24 jam |

Teruskan SOS segera. Sesuaikan target dengan kontrak dan kebijakan. Eskalasi awal bergerak dari supervisor lokasi ke koordinator area, manajer operasional lalu direktur operasional. Atur jalur per organisasi dan lokasi termasuk pengganti saat petugas tidak bertugas. Contohnya, teruskan kekurangan personel yang belum diterima setelah 15 menit kepada koordinator area.

Masalah bergerak dari Baru ke Diterima, Sedang ditangani, Menunggu verifikasi dan Selesai. Izinkan pembukaan kembali. Hindari duplikasi masalah aktif yang sama. Simpan penanggung jawab, waktu respons, tindakan, bukti bila diperlukan dan riwayat perubahan.

Dahulukan notifikasi dashboard untuk peringatan relevan dan push mobile untuk operasi dan darurat. Sediakan WhatsApp Business API untuk eskalasi penting sesuai konfigurasi organisasi, email untuk rekap dan administrasi serta alarm suara dashboard untuk SOS dan darurat.

### Ringkasan otomatis (Q18)

Pada awal shift laporkan kesiapan dan kekurangan, pada pertengahan shift laporkan kondisi layanan dan masalah aktif, lalu pada akhir shift laporkan realisasi kehadiran, insiden dan pekerjaan tertunda. Gunakan waktu lokal tiap lokasi termasuk untuk shift lintas tengah malam.

## Keputusan putaran 3 — Kehadiran dan validasi absensi

### Monitoring (Q19–Q22)

Sediakan tab atau submenu Kehadiran & Shift, Matriks Kehadiran, Pengecualian Absensi, Validasi Manual, Koreksi Kehadiran, Kehadiran Luring, Kehadiran Darurat, Riwayat Kehadiran dan Riwayat Persetujuan. Gunakan sumber catatan yang sama.

Tabel mendukung pilihan kolom, pencarian, filter tersimpan, pengurutan dan ekspor sesuai akses. Tampilkan personel, ID karyawan, organisasi, lokasi, layanan, pos atau area, shift, waktu masuk dan pulang, keterlambatan, durasi kerja, status kehadiran, verifikasi, metode dan akses detail.

Matriks bulanan memakai satu sel per personel per tanggal bertugas dengan legenda dan rincian setiap penugasan sesuai ADR 0006. Contoh kode meliputi H (hadir), T (terlambat), S (sakit), I (izin), A (alpa), L (libur) dan PT (perlu tinjauan).

Panel detail menyatukan identitas, penugasan, jadwal, kebijakan efektif, waktu masuk dan pulang, titik absensi dan radius pada peta, bukti sesuai akses, status verifikasi wajah dan lokasi, metode, kronologi, pengecualian, koreksi serta persetujuan. Jangan tampilkan data biometrik mentah, template wajah atau skor internal kepada pengguna operasional.

### Pemeriksaan (Q23–Q25)

- Peringatkan supervisor jika personel belum check-in melewati toleransi. Ikuti kebijakan efektif untuk radius dan akurasi GPS. Tinjau kegagalan wajah berulang, indikasi manipulasi lokasi, pengajuan ganda dan konflik bukti.
- Ingatkan personel yang belum check-out. Periksa pulang awal, kehadiran tanpa jadwal, penugasan tumpang tindih dan durasi tidak wajar. Kehadiran luring wajib ditinjau setelah sinkronisasi.
- Jelaskan alasan deteksi. Pisahkan risiko pemeriksaan dari urgensi operasional. Risiko tinggi mencakup indikasi manipulasi, konflik identitas dan bukti tidak valid. Risiko sedang mencakup pengecualian radius dan kehadiran tanpa jadwal. Risiko rendah mencakup keterlambatan dan lupa check-out. Kelompok administratif mencakup koreksi jadwal dan kelengkapan catatan.
- Konfigurasikan ambang pola berulang per personel dan lokasi untuk keterlambatan, lupa check-out, radius, kegagalan verifikasi, GPS dan koreksi. Periksa kemungkinan gangguan perangkat, jaringan dan konfigurasi. Deteksi tidak otomatis memicu sanksi atau pemotongan gaji.

### Keputusan dan koreksi (Q26–Q29)

Pertahankan tabel hanya baca sesuai ADR 0013. Dari detail, buka antrean web terpisah dengan aturan backend yang sama dengan mobile. Peninjau dapat menyetujui, menolak atau meminta kelengkapan. Larang persetujuan sendiri dan pertahankan persetujuan independen saat mengonfigurasi kewenangan.

| Pengajuan | Pemeriksa | Penyetuju akhir |
|---|---|---|
| Lupa check-out, pengecualian radius yang boleh ditinjau, kehadiran luring normal | Supervisor | Supervisor berwenang |
| Koreksi waktu masuk atau pulang, validasi manual melewati 24 jam, dugaan manipulasi | Supervisor | HR berwenang |
| Kehadiran darurat | Supervisor pengaju | HR atau pejabat independen |
| Koreksi periode payroll terkunci | HR | Pejabat berwenang sesuai prosedur revisi |

Q51 memperjelas bahwa supervisor dapat melengkapi jam pulang yang belum tercatat berdasarkan bukti. HR menyetujui perubahan jam yang sudah tercatat dan menangani dugaan manipulasi. Jika supervisor mengajukan, wajib ada penyetuju independen. Periode terkunci mengikuti revisi resmi. Ikuti ADR 0010, 0015 dan 0025 untuk bukti dan persetujuan.

Ikuti [ADR 0030](../../docs/adr/0030-revisi-kehadiran.md). Simpan nilai asli dan koreksi, alasan, bukti, pengaju, penyetuju, waktu keputusan dan dampak penghitungan ulang.

Untuk gangguan bersama, dukung pemilihan dan pengelompokan pengajuan, bukti gangguan bersama, penanggung jawab massal, pratinjau dampak dan hasil per pengajuan. Proses hanya kasus yang memenuhi syarat. Periksa kasus risiko tinggi, konflik identitas dan kasus yang wajib diperiksa individual satu per satu.

### Gangguan, rekonsiliasi dan klarifikasi (Q30–Q32)

Pusat monitoring menampilkan kegagalan pengajuan yang diketahui server, sinkronisasi tertunda yang diketahui, kegagalan verifikasi wajah, gangguan GPS, konflik dan lokasi terdampak. Bedakan gangguan teknis dari ketidakhadiran. Jangan memperkirakan isi perangkat luring sebagai fakta.

Sebelum penutupan periode, cocokkan penugasan dan absensi dua arah. Periksa catatan tanpa waktu pulang, duplikasi, pengajuan tertunda, konflik izin, lembur belum disetujui, selisih BKO, koreksi terbuka dan bukti belum diperiksa. Pisahkan penghalang penutupan dari peringatan administratif.

Personel dapat mengajukan klarifikasi via mobile atas status alpa, jam kerja, penugasan, bukti belum tercatat atau penolakan dengan bukti baru. Sediakan nomor pengajuan, alasan, bukti, status, riwayat keputusan dan batas waktu yang dapat dikonfigurasi. Ikuti prosedur revisi resmi untuk periode terkunci.

## Keputusan putaran 4 — Jadwal dan penugasan

### Perencanaan (Q33–Q35)

Kelompokkan Kalender Jadwal, Matriks Shift, Template Shift, Pola Rotasi, Kebutuhan Personel, Penjadwalan Otomatis, Pengganti & BKO, Pertukaran Shift, Pengajuan Lembur, Persetujuan Jadwal dan Riwayat Perubahan dalam tab terkait.

Sediakan tampilan harian, mingguan, bulanan, per personel, lokasi, pos atau area dan layanan. Draf mendukung seret dan lepas, salin-tempel, seleksi banyak sel, batalkan dan ulangi. Bedakan sel kosong, libur, cuti dan izin. Matriks menghitung kebutuhan, jumlah terjadwal dan kekurangan per shift saat disunting, total jam dan potensi lembur.

### Rotasi dan simulasi (Q36–Q39)

Sediakan pola 6–1, 5–2, 4–2, dua pagi lalu dua malam dan dua libur, dua pagi lalu dua siang, dua malam dan dua libur, shift tetap serta siklus kustom. Validasi setiap hasil dengan kebijakan kerja dan istirahat.

Susun rekomendasi draf berdasarkan kebutuhan per shift dan pos atau area, ketersediaan, rotasi dan kompetensi. Wajibkan personel aktif, penempatan sah, kompetensi dan sertifikasi wajib, tanpa konflik waktu atau izin, sakit dan cuti yang disetujui, serta patuhi batas kerja dan istirahat. Optimalkan pemerataan malam dan libur, biaya lembur, preferensi personel, konsistensi tim dan sedikitnya perubahan. Jelaskan pemilihan, kekurangan dan alternatif yang sah. Publikasi memerlukan pengguna berwenang.

Bandingkan skenario tanpa mengubah jadwal terbit berdasarkan pemenuhan, potensi lembur, BKO, pos kosong dan konflik wajib. Batasi biaya sesuai kewenangan.

### Validasi dan publikasi (Q40–Q43)

Ikuti ADR 0006 dan 0019. Dukung beberapa penugasan sehari dengan identitas, masuk, pulang dan durasi tersendiri. Periksa perjalanan, istirahat dan total jam lintas penugasan sebelum persetujuan.

Validasi draf, minta persetujuan bila wajib, lalu terbitkan. Jadwal berjalan hingga selesai dan terkunci. Revisi mempertahankan jadwal terbit sampai penggantinya diterbitkan. Perubahan isi draf membatalkan persetujuan sebelumnya.

Blokir pelanggaran wajib termasuk pos kritis sesuai kebijakan. Kekurangan lain dapat diterbitkan jika jumlahnya jelas, alasan tercatat dan pejabat operasional menyetujui. Buat masalah operasional untuk mencari pengganti.

Kirim pemberitahuan mobile saat publikasi. Personel dapat menandai sudah membaca, mengonfirmasi kesiapan, melaporkan kendala atau mengajukan pertukaran. Supervisor memantau respons. Ketiadaan respons tidak menetapkan penolakan atau mangkir.

### Pengganti dan BKO (Q44–Q47)

Prioritaskan cadangan lalu personel tersedia di lokasi yang sama, kemudian cadangan lalu personel tersedia di lokasi lain dalam organisasi yang sama, terakhir kandidat yang memenuhi syarat lembur. Validasi kompetensi, penempatan, jadwal, perjalanan dan jam kerja. Wajibkan otorisasi sebelum menugaskan.

BKO pengganti mempertahankan kebutuhan. BKO tambahan menambah kebutuhan. Lintas lokasi dan darurat merupakan atribut independen. Ikuti ADR 0019 untuk template tujuan. Untuk BKO lintas lokasi, periksa dampak pada lokasi asal, minta persetujuan penanggung jawab asal lalu tujuan, tambahkan persetujuan bila memicu lembur, beri tahu personel lalu aktifkan penugasan.

Ikuti [ADR 0031](../../docs/adr/0031-penggantian-tengah-shift.md) untuk penggantian setelah check-in. Uji contoh satu pos 07.00–19.00 dengan A hadir hingga 12.00 dan B mulai 13.00 hingga selesai. Kebutuhan tetap satu dengan kekosongan satu jam.

### Pertukaran, lembur dan darurat (Q48–Q50)

Personel mengajukan pertukaran via mobile. Setelah persetujuan rekan, validasi jadwal dan kompetensi. Supervisor menyetujui dengan pemeriksaan ulang konflik dan jam kerja saat keputusan akhir. Terbitkan revisi lalu beri tahu kedua personel.

Pantau rencana, pengajuan, persetujuan, realisasi, lembur belum disetujui, akumulasi per personel, estimasi biaya sesuai akses dan distribusi per lokasi serta layanan. Pisahkan durasi aktual, kelayakan dan persetujuan penggajian sesuai ADR 0015.

Tandai penugasan darurat, wajibkan alasan dan persetujuan pejabat piket berwenang, beri tahu pihak terkait segera, catat waktu respons, periksa jam kerja dan dampak lokasi asal serta lakukan tinjauan administratif setelah kejadian. Pertahankan aturan keselamatan, kompetensi dan kewenangan.

Q51 memperjelas matriks persetujuan putaran 3 di atas.

## Keputusan putaran 5 — Karyawan, organisasi dan hak akses

### Struktur dan direktori (Q52–Q59)

Kelompokkan navigasi menurut organisasi, divisi dan jabatan, lokasi dan layanan beserta pos atau area, klien dan kontrak, serta akun dan lingkup akses. Pertahankan hubungan masing-masing secara terpisah. Hierarki pengawasan dapat diatur per organisasi, mendukung pengganti sementara dan menolak hubungan berputar. Sediakan pengelompokan wilayah dan area opsional untuk filter, pemantauan serta kewenangan.

Direktori mencakup tambah karyawan, impor dan ekspor, penempatan, mutasi, kontrak kerja, kompetensi, sertifikasi, dokumen dan masa berlaku, onboarding, offboarding dan riwayat. Profil terpadu memuat identitas, status, jabatan, divisi, atasan, tanggal bergabung, kontrak, penempatan utama dan tambahan, jadwal, rotasi, kehadiran, saldo dan pengajuan izin serta cuti, lembur, kompetensi, dokumen, akun, peran, perangkat dan riwayat. Periksa akses setiap tab dan data sensitif.

Status kepegawaian mencakup Draf, Onboarding, Aktif, Ditangguhkan, Proses keluar, Berhenti dan Diarsipkan. Pisahkan status akun, kesiapan bertugas dan kondisi kehadiran. Pertahankan identitas internal permanen. Periksa nomor induk dalam organisasi, identitas resmi yang diperlukan, kontak, akun dan riwayat kerja. Peringatkan kemungkinan duplikasi tanpa menggabungkan otomatis atau mencari lintas organisasi tanpa izin.

Impor Excel memakai template, validasi, pratinjau nilai lama dan baru, konfirmasi, pemrosesan dan laporan per baris. Bedakan data baru, perubahan, duplikasi dan kesalahan. Dukung unduhan dan pengulangan baris gagal serta audit massal.

### Penempatan dan kelayakan (Q60–Q64)

Catat periode penempatan, maksimal satu penempatan utama aktif dan beberapa tambahan yang sah. Pertahankan sejarah. Sebelum menyetujui mutasi terjadwal, tampilkan dampak pada jadwal mendatang dan terbit, BKO, kehadiran terbuka, persetujuan tertunda, kebutuhan pengganti, supervisor, akses dan kebijakan tujuan. Terapkan pada waktu efektif.

Bedakan mutasi permanen, penempatan sementara, penempatan tambahan, BKO, promosi, rotasi jabatan dan perubahan layanan beserta dampak dan persetujuannya. Proses perpindahan antarorganisasi secara terpisah. Pertahankan batas khusus Driver menurut ADR 0022 dan 0023.

Pantau kontrak kerja, sertifikasi, kartu anggota Security, SIM, pelatihan dan dokumen kelayakan sesuai pekerjaan. Pengingat bawaan pada 90, 60, 30, 14 dan 7 hari sebelum kedaluwarsa dapat diatur. Saat kedaluwarsa periksa kelayakan sesuai persyaratan tugas. Bedakan kompetensi wajib dari nilai tambah per lokasi, layanan dan penugasan untuk penjadwalan otomatis.

### Kewenangan (Q65–Q70)

Pisahkan jabatan, divisi, layanan, peran, lingkup dan tindakan. Pertahankan sepuluh peran yang ada. Tambahkan profil Direktur, Manajer Operasional, Finance dan Koordinator Wilayah melalui backend setelah matriks disepakati. Pertahankan kewajiban autentikasi web ADR 0024. Perubahan jabatan memerlukan proses pemberian akses tersendiri.

Backend memeriksa kewenangan minimum per tindakan untuk melihat, menambah, mengubah, menonaktifkan, menyetujui, menerbitkan, mengekspor, melihat data sensitif dan mengelola akses. Pratinjau akses efektif menampilkan organisasi, lokasi, perubahan sebelum dan sesudah, sumber kewenangan dari setiap peran serta konflik.

Pelimpahan memerlukan periode, batas tindakan, organisasi dan lokasi, alasan, persetujuan dan riwayat tindakan. Cabut otomatis saat berakhir. Larang pelimpahan berantai, kewenangan melebihi pemberi dan persetujuan sendiri.

Periksa setiap hari ketidaksesuaian kritis dan lakukan tinjauan admin berkala. Cakup akun karyawan berhenti, akses lokasi lama, pelimpahan kedaluwarsa, akun tanpa peran, akses sensitif, akun lama tidak digunakan dan konflik pengaju dengan penyetuju.

### Penerimaan, penghentian dan privasi (Q71–Q75)

Sesuaikan daftar kesiapan dengan layanan dan kebijakan. Periksa identitas, kontrak, divisi, jabatan, atasan, lokasi, kompetensi, dokumen, akun, kewenangan, perangkat, registrasi wajah sesuai kebijakan dan jadwal pertama.

P0 mengikuti [ADR 0032](../../docs/adr/0032-periode-kerja-dan-akses.md). Pada waktu efektif, nonaktifkan akun terkait sesuai hubungan kerja, cabut sesi web dan mobile, akses perangkat serta kewenangan terkait. Tandai jadwal mendatang untuk penggantian, tinjau dan alihkan BKO bila perlu, alihkan persetujuan tertunda, pertahankan riwayat sesuai kebijakan, proses penggajian terakhir dan audit semua tindakan. Saat kembali bekerja, verifikasi identitas dalam organisasi yang sama, buat periode baru, periksa ulang kontrak, penempatan, perangkat dan kebutuhan biometrik serta tetapkan akses baru.

Batasi Super Admin pada informasi operasional terbatas, HR pada kebutuhan kepegawaian, Finance pada pembayaran, supervisor pada operasi tim, auditor pada lingkup pemeriksaan, karyawan pada datanya sendiri dan klien pada layanan kontrak. Pertahankan penyamaran serta pengecualian identitas Driver sesuai kontrak.

Audit pembuatan dan perubahan karyawan, pembukaan dokumen sensitif, ekspor, jabatan, penempatan, kewenangan, reset autentikasi dan perangkat, persetujuan massal, mutasi dan penghentian. Catat pelaku, waktu, organisasi, tindakan, alasan bila perlu, hasil dan perubahan relevan. Kecualikan kata sandi, token, biometrik mentah dan isi dokumen pribadi.

## Keputusan putaran 6 — Operasional layanan

### Fondasi bersama (Q76–Q78)

Ringkasan Operasional menghubungkan dashboard Security, Cleaning, Driver dan Manpower. Masing-masing memuat indikator, penugasan, masalah, aktivitas terbaru, kinerja lokasi, laporan dan riwayat tindakan. Gunakan data bersama untuk karyawan, jadwal, kehadiran, kontrak dan akses. Backend memeriksa layanan aktif, kontrak, lokasi dan kewenangan. Satukan penanganan serta eskalasi masalah sesuai putaran 2 dengan rincian khusus layanan.

### Security (Q79–Q89)

- Kelompokkan ringkasan, monitoring dan penugasan pos, patroli, buku mutasi digital, serah terima, tamu dan kendaraan, inventaris pos, insiden, SOS dan laporan. Tampilkan kebutuhan, jumlah petugas di pos dan kekurangan. Bedakan check-in lokasi dari keberadaan di pos. Atur tingkat kritis, kebutuhan minimum, kompetensi, jam, kewajiban serah terima, instruksi dan penanggung jawab per pos.
- Konfirmasi keberadaan opsional per pos melalui QR, aplikasi, Danru, foto kondisi bila perlu atau pemeriksaan berkala dengan batas frekuensi dan privasi.
- Pantau patroli direncanakan, lengkap, berjalan, belum dimulai, terlewat, checkpoint terverifikasi dan temuan. Buka detail rute, petugas, waktu, titik terlewat dan alasan. Pertahankan versi aturan penugasan berjalan. Atur urutan wajib atau bebas, jendela waktu, toleransi, durasi minimum dan maksimum, frekuensi, foto, instruksi, formulir kondisi dan pelaporan temuan.
- Tinjau titik terlewat, pemindaian di luar jadwal atau berulang, waktu tempuh tidak wajar, lokasi tidak sesuai, patroli belum selesai dan QR rusak. Bedakan kendala teknis dari pelanggaran berdasarkan bukti dan alasan.
- Buku mutasi digital mencatat waktu, lokasi, pos, petugas, kategori, keterangan, bukti bila perlu dan riwayat koreksi. Teruskan temuan terbuka. Serah terima normal, tumpang tindih atau darurat mencakup kondisi, inventaris, kunci dan akses, kendaraan terkait, kejadian, masalah, catatan serta konfirmasi penerima. Supervisor memeriksa selisih. Catat dan eskalasi kekosongan saat pengganti terlambat.
- Aktifkan pengelolaan tamu per lokasi bila diperlukan. Catat kunjungan, tujuan, pihak yang dikunjungi, kartu, kendaraan bila perlu, persetujuan, waktu masuk dan keluar. Tampilkan tamu yang belum keluar dan daftar aktif saat darurat. Batasi identitas dan masa simpan sesuai kebutuhan.
- Klasifikasikan kehilangan, kerusakan, akses tidak sah, gangguan keamanan, kecelakaan, kebakaran, keadaan medis, bencana, temuan mencurigakan dan lainnya. Laporan resmi memuat nomor, prioritas, lokasi, kronologi, bukti, penanggung jawab, tindakan, hasil, riwayat perubahan dan persetujuan.
- Panel SOS menampilkan lokasi terakhir yang tersedia, pos, petugas, waktu, durasi dan status. Sediakan tindakan menerima, melihat lokasi, menghubungi, mengeskalasi dan menyelesaikan dengan alasan. Kirim segera ke pejabat piket melalui beberapa kanal tersedia. Tampilkan kegagalan pengiriman, alarm sesuai izin browser, waktu respons, catatan tindakan dan eskalasi otomatis.

### Cleaning (Q90–Q96)

- Kelompokkan ringkasan, gedung, lantai, area, standar, template checklist, jadwal, penugasan tim, monitoring, inspeksi, pekerjaan ulang, bahan, peralatan, temuan, keluhan dan laporan. Pertahankan paket kerja bersama. Bedakan target, pekerjaan dilaporkan selesai, diperiksa dan lulus per area.
- Beri identitas dan tenggat per pelaksanaan berulang dalam menit, jam, shift, hari, minggu, bulan atau insidental. Atur bobot, batas lulus dan kriteria kritis yang dapat menggagalkan inspeksi terlepas dari total nilai.
- Saat gagal, identifikasi item, tugaskan ulang, beri tahu petugas, kumpulkan bukti perbaikan dan inspeksi ulang sampai lulus atau dieskalasi. Simpan seluruh bukti, hasil, jumlah pengulangan dan durasi.
- Dahulukan penggunaan bahan, kondisi alat dan peringatan stok minimum. Lanjutkan stok lokasi, permintaan isi ulang, penggunaan, perawatan, kerusakan dan penggantian alat sebelum pengadaan lengkap.
- Atur QR area, foto sebelum dan sesudah, checklist wajib, waktu mulai dan selesai, temuan dan verifikasi supervisor sesuai area dan kontrak. Sediakan pengecualian QR rusak atau gangguan koneksi dengan pemeriksaan bukti.

### Driver (Q97–Q101)

Q97 memperbarui Q12 sesuai [ADR 0023](../../docs/adr/0023-driver-outsourcing.md). Pertahankan mode lama saat migrasi tanpa perpindahan massal paksa. Untuk outsourcing, pantau kebutuhan dan posisi per klien serta kontrak, penempatan, jadwal, kehadiran, kesiapan, pengganti, BKO, waktu kerja, lembur, dokumen dan SIM, penilaian klien, pengaduan dan laporan. Jangan kumpulkan rincian perjalanan atau kendaraan.

Pisahkan kebutuhan, posisi terisi, terjadwal, hadir, butuh pengganti, kosong, akan kosong dan lembur menunggu konfirmasi. Izin tidak mengosongkan posisi. Batasi BKO pada klien yang sama tanpa pool cadangan. Laporkan kekurangan bila tidak ada kandidat.

Catat mulai dan akhir kerja, durasi aktual termasuk waktu menunggu saat siap bekerja, istirahat, potensi lembur, konfirmasi PIC, verifikasi supervisor, persetujuan HR dan selisih. Ingatkan masa berlaku SIM, kontrak kerja dan kontrak klien, pengunduran diri, posisi kosong, kebutuhan pengganti, lembur tertunda dan pengaduan terbuka. Akhir kontrak klien memicu tinjauan penempatan tanpa otomatis mengakhiri hubungan kerja.

### Manpower (Q102–Q105)

Kelompokkan ringkasan, kebutuhan, penempatan, jenis dan target pekerjaan, penugasan harian, hasil, produktivitas, kualitas, kendala serta laporan. Gunakan target individu atau tim dan satuan sesuai pekerjaan seperti paket, unit, barang, dokumen, entri, tiket atau jam layanan. Pisahkan hasil dilaporkan, diterima dan ditolak. Hitung pencapaian final dari hasil terverifikasi yang diterima. Bandingkan hanya pekerjaan dengan kondisi dan satuan sebanding. Catat penyebab, durasi, dampak, bukti dan tindakan atas gangguan mesin, material, sistem, instruksi klien, tenaga kerja, tugas tambahan atau kendala lain.

### Evaluasi lintas layanan (Q106–Q108)

Bobot awal nilai performa lokasi dalam persen dapat dikonfigurasi dengan versi dan tanggal efektif. Tandai data belum cukup. Pertahankan penilaian individu Driver secara terpisah.

| Komponen | Security | Cleaning | Driver | Manpower |
|---|---:|---:|---:|---:|
| Pemenuhan shift | 30 | 25 | 40 | 30 |
| Ketepatan waktu | 15 | 10 | 15 | 15 |
| Pelaksanaan layanan | 25 | 25 | 15 | 25 |
| Kualitas layanan | 15 | 25 | 15 | 15 |
| Penyelesaian masalah | 10 | 10 | 10 | 10 |
| Penilaian klien | 5 | 5 | 5 | 5 |

Hubungkan pengaduan ke klien, kontrak, lokasi, layanan dan kejadian. Catat penerimaan, klasifikasi, prioritas, penanggung jawab, tindakan, bukti, verifikasi, penyelesaian serta waktu respons dan penyelesaian.

Siapkan laporan otomatis per shift (pemenuhan, aktivitas, serah terima), harian (kehadiran, hasil, insiden), mingguan (tren dan masalah berulang), bulanan (kontrak, kualitas, pencapaian) dan insidental (kejadian dan tindakan). Pisahkan laporan internal dan klien sesuai akses dan kontrak. Distribusi eksternal memerlukan mekanisme berwenang. Ketentuan khusus rekap berfoto ADR 0026 tetap berlaku.

## Keputusan putaran 7 — Kontrak dan portal klien

### Klien dan kontrak (Q109–Q115)

Satukan navigasi ringkasan, direktori klien, kontrak, lokasi layanan, kebutuhan personel, SLA dan standar, PIC, amandemen, perpanjangan, pengaduan, evaluasi dan riwayat dengan sumber data Lokasi Operasional. Ikuti [ADR 0033](../../docs/adr/0033-versi-kontrak-layanan.md).

Catat nomor, nama, klien, periode, lokasi, layanan, kebutuhan minimum, kompetensi, jam layanan, pola shift, SLA, standar, nilai dan metode penagihan, PIC internal dan klien, dokumen, amandemen serta izin berbagi informasi. Pisahkan izin informasi komersial dan dokumen sensitif.

Status meliputi Draf, Menunggu persetujuan, Disetujui, Terjadwal, Aktif, Berakhir dan Diarsipkan, serta Ditangguhkan, Dihentikan lebih awal dan Dibatalkan sebelum berlaku. Gunakan persetujuan dan kedua batas tanggal menurut waktu lokal lokasi secara konsisten termasuk pada daftar lokasi dan portal.

Pengingat perpanjangan dapat diatur. Bawaan H-120 persiapan evaluasi, H-90 evaluasi performa, H-60 negosiasi, H-30 konfirmasi, H-14 kesiapan dan H-7 eskalasi. Wajibkan persetujuan perpanjangan. Saat berakhir hentikan akses operasional dan penugasan baru di luar periode, identifikasi personel terdampak, rencanakan penempatan ulang, periksa pekerjaan dan pengaduan terbuka, siapkan rekap akhir dan penyelesaian penagihan serta pertahankan riwayat sesuai kebijakan. Hubungan kerja tetap terpisah.

### Kebutuhan dan SLA (Q116–Q121)

Rinci kebutuhan kontraktual per shift dan pos sebagai dasar perencanaan. Tampilkan serta jelaskan selisih target operasional. Tetapkan satuan, rumus, periode, pengecualian, sumber dan target per SLA untuk pemenuhan, ketepatan waktu, patroli, inspeksi, respons dan penyelesaian pengaduan serta penyediaan pengganti. Pilih metrik kontrak secara eksplisit antara pemenuhan shift berjalan, penugasan dan durasi. Satu pos wajib 12 jam dengan jeda kosong satu jam menghasilkan 11/12 atau 91,67% pemenuhan durasi.

Dashboard per klien memperlihatkan status, periode, sumber hitung, kejadian dan tindakan perbaikan. Pisahkan aktual dari proyeksi risiko berdasarkan realisasi, sisa periode dan asumsi yang terlihat. Estimasikan konsekuensi finansial sesuai formula kontrak yang disahkan. Cegah pengurangan ganda satu kejadian, dukung pemeriksaan dan sengketa, serta wajibkan persetujuan Finance sebelum finalisasi. Penalti kontrak tidak otomatis mengurangi gaji.

### Portal dan akses (Q122–Q130)

Pisahkan portal dari administrasi internal. Sediakan ringkasan, lokasi, kontrak, pemenuhan personel, monitoring layanan, SLA dan performa, pengaduan, permintaan, persetujuan, laporan, penagihan serta pengaturan akun sesuai kontrak. Ringkasan menampilkan lokasi dan layanan aktif, kebutuhan, personel hadir mengisi kebutuhan, pemenuhan shift berjalan, SLA terpenuhi, pengaduan aktif, persetujuan tertunda, tren, status lokasi, aktivitas, perkembangan pengaduan, laporan terbaru dan pemberitahuan.

Agregat bawaan mencakup kebutuhan, hadir, kekurangan dan pengganti. Nama, jam aktual dan jabatan operasional yang diperlukan memerlukan izin kontrak. Kecualikan kontak dan identitas pribadi, medis, gaji, nominal lembur individu, biometrik dan disiplin internal. Ikuti ADR 0005 dan 0026. Larang akses langsung bukti kehadiran. Lampiran berfoto disiapkan admin internal dengan izin kontrak yang nonaktif secara bawaan dan persetujuan penggunaan data. Tahan akses bukti pekerjaan Cleaning sampai aturan khusus dan pemeriksaan privasi disepakati.

Security menampilkan pemenuhan pos, patroli dan insiden yang diizinkan. Cleaning menampilkan pekerjaan, inspeksi dan kualitas. Driver menampilkan posisi, kesiapan, kehadiran dan lembur sesuai hak. Manpower menampilkan pemenuhan dan hasil terverifikasi. Lindungi strategi keamanan, investigasi dan masalah internal.

Profil portal meliputi PIC Utama, PIC Operasional, PIC Lokasi, PIC Finance, PIC Auditor dan Viewer. Pertahankan aturan Driver per mode. Backend memeriksa perusahaan klien, kontrak, lokasi, layanan, periode dan tindakan. Ikuti [ADR 0034](../../docs/adr/0034-identitas-dan-akses-portal.md). PIC Utama dapat meminta pengguna baru, perubahan kewenangan atau lokasi, pencabutan, penggantian PIC dan pelimpahan sementara. Admin penyedia berwenang memverifikasi sebelum pemberian akses dan dapat segera mencabut akses mendesak.

Masa penyelesaian bawaan 30 hari dapat diatur. Batasi pada laporan dan unduhan yang diizinkan untuk periode lalu, konfirmasi lembur, tagihan akhir serta pengaduan terkait. Tutup otomatis akses kontrak sesudahnya.

### Permintaan dan evaluasi (Q131–Q134)

Terima permintaan tambahan atau penggantian personel, tambahan jam, perubahan shift, Cleaning khusus, penjagaan tambahan, kebutuhan Driver dan perubahan kontrak. Periksa operasi, ketersediaan, biaya dan kebutuhan amandemen. Lanjutkan penawaran atau konfirmasi, persetujuan klien dan internal, jadwal, pelaksanaan dan verifikasi. Lewati langkah yang tidak relevan sesuai kontrak tanpa melewati otorisasi perubahan komersial.

Hubungkan pengaduan mandiri dengan Q107. Sediakan lokasi, layanan, kategori, bukti yang diizinkan, nomor tiket, progres, tanggapan, permintaan buka kembali dan penilaian penyelesaian. Pisahkan komunikasi klien dari investigasi internal. Evaluasi berkala per periode, kontrak, lokasi dan layanan meliputi disiplin, kualitas, ketepatan waktu, respons supervisor, penyelesaian dan kepuasan. Tampilkan jumlah responden serta tanggapan penyedia tanpa sanksi otomatis.

### Dokumen dan sengketa (Q135–Q138)

Pusat dokumen memuat kontrak dan amandemen yang diizinkan, laporan harian, mingguan, bulanan, rekap, SLA, berita acara, dokumen penagihan serta riwayat unduhan. Batasi pada versi disetujui dan diterbitkan. Pisahkan pemeriksaan laporan bulanan dari distribusi final. Setelah verifikasi internal, klien menyetujui atau mengembalikan dengan catatan. Revisi bila perlu sebelum finalisasi dan penguncian. Catat pengguna, waktu, versi dan catatan. Diam tidak berarti menyetujui.

PIC Finance hanya melihat tagihan disetujui dan diterbitkan, nomor, periode, nilai layanan, penyesuaian, tambahan disetujui, penalti, pajak sesuai dokumen resmi, total, status pembayaran dan dokumen pendukung yang diizinkan. Rahasiakan biaya internal, margin dan komponen gaji individu. Keberatan atas laporan atau tagihan memiliki referensi, bagian atau nilai sengketa, bukti, penanggung jawab, batas respons, hasil dan riwayat revisi.

### Peluncuran (Q139–Q140)

Pisahkan aktivasi portal, Roster, Billing, pengaduan, permintaan layanan dan dokumen kontraktual. Mulai dengan klien percontohan yang disetujui. Urutan aktivasi mencakup monitoring hanya baca, kehadiran agregat dan pemenuhan, SLA dan laporan, pengaduan dan evaluasi, permintaan dan persetujuan, lalu dokumen dan penagihan. Perluasan menunggu uji isolasi data, kewenangan, akurasi metrik dan penerimaan pengguna serta kelayakan produksi tiap fitur.

## Keputusan putaran 8 — Laporan, payroll dan penagihan

### Pusat laporan (Q141–Q145)

Pertahankan Monitoring Operasional, Rekap dan Tata Kelola sesuai ADR 0003. Kelompokkan kehadiran, jadwal dan shift, BKO, lembur, izin dan cuti, layanan, performa lokasi, SLA, kontrak, penggajian, penagihan, audit dan riwayat ekspor. Izinkan penyimpanan filter bernama untuk organisasi, klien, wilayah, lokasi, layanan, divisi, jabatan, supervisor, personel, shift, periode, status kehadiran dan persetujuan serta kontrak sesuai akses saat digunakan.

Perluas cakupan awal ADR 0003 ke Excel, CSV, PDF, ZIP, cetak dan API terotorisasi dengan izin dan batas data per format. Jadwalkan laporan awal dan akhir shift, harian, mingguan, bulanan atau periode khusus mengikuti waktu lokal, periode kerja, hak penerima dan persetujuan. Gunakan akses terautentikasi untuk laporan sensitif. Proses ekspor besar di latar belakang meski halaman ditutup. Tampilkan status, progres, tindakan termasuk pembatalan dan konfirmasi, kedaluwarsa serta riwayat unduhan.

### Rekap (Q146–Q149)

Rekap per personel memisahkan hari, penugasan dan durasi tanpa hitung ganda. Rinci kewajiban hadir, hadir reguler, BKO pengganti dan tambahan, jumlah dan durasi keterlambatan, pulang awal, izin, sakit, cuti, alpa, jam aktual, lembur disetujui, koreksi dan tinjauan tertunda. Agregasi menurut lokasi, kontrak, klien, layanan, wilayah, supervisor, divisi dan organisasi menggunakan konteks saat bekerja agar mutasi tidak mengubah riwayat.

Selesaikan rekap berfoto sesuai [ADR 0026](../../docs/adr/0026-rekap-berfoto-untuk-penagihan.md) termasuk izin, batas distribusi, bukti per penugasan, kelompok layanan, watermark draf, batas PDF, ZIP terenkripsi, pemeriksaan bukti hilang, persetujuan independen, versi final, revisi dan audit. Penjadwalan umum tidak mengubah jalur khusus ini.

Sediakan tautan dari setiap selisih ke sumber. Bedakan penghambat penutupan rekap, payroll dan billing untuk jam pulang hilang, tinjauan, duplikasi, lembur tertunda, koreksi terbuka, BKO belum terpetakan, bukti tidak lengkap dan selisih durasi.

### Payroll (Q150–Q160)

1. Prioritaskan rekap siap payroll dan ekspor ke sistem penggajian.
2. Aktifkan perhitungan nominal, simulasi dan rekonsiliasi setelah validasi aturan, kepatuhan dan hasil.
3. Lanjutkan finalisasi, slip dan integrasi pembayaran dengan otorisasi terpisah untuk transfer langsung.

Batasi modul nominal pada HR dan Finance berwenang. Sediakan ringkasan, periode, komponen, struktur, rekap, lembur, penyesuaian, simulasi, rekonsiliasi, persetujuan, slip, ekspor pembayaran dan riwayat. Periode per organisasi memakai bulan kalender secara bawaan, mendukung batas bulanan khusus, mingguan, dua mingguan dan periode khusus disetujui. Selesaikan konflik periode sebelum perhitungan.

Versikan komponen dan tanggal efektif untuk gaji pokok, tunjangan jabatan, lokasi, makan, transportasi dan malam, lembur, insentif, BKO, bonus, potongan sah, iuran, pajak, cicilan berizin dan koreksi. Tinjau formula sesuai ketentuan sebelum digunakan. Telusuri struktur efektif menurut organisasi, wilayah, lokasi, layanan, jabatan, kontrak kerja dan individu. Deteksi konflik sebelum menghitung.

Ikuti ADR 0015. Pisahkan jam aktual, reguler, tambahan, lembur memenuhi kebijakan dan disetujui. Periksa selisih sebelum finalisasi. Atur kombinasi honor pengganti dan tambahan, transportasi, tunjangan tujuan, kompensasi darurat dan lembur agar tidak ganda. Catat sumber biaya dan lokasi pelaksanaan.

Bandingkan komponen antarperiode. Tandai perubahan tidak biasa, nominal kosong, perubahan rekening dan potensi pembayaran ganda. Urutan proses mencakup rekonsiliasi kehadiran, verifikasi supervisor lalu HR, perhitungan, pemeriksaan Finance, persetujuan pejabat berwenang, penguncian dan persiapan pembayaran. Pembuat tidak boleh menjadi satu-satunya penyetuju akhir. Periksa ulang perubahan setelah persetujuan.

Slip mobile setelah pengesahan hanya untuk pemilik dan pejabat berwenang dengan autentikasi sesuai akses. Tampilkan periode, penghasilan, potongan, lembur, BKO, total bersih, PDF, riwayat dan keberatan. Mulai integrasi dengan ekspor bank tervalidasi, lalu sistem payroll dan akuntansi. Rekonsiliasi hasil per personel dan periksa duplikasi sebelum mengulang pembayaran gagal.

### Billing (Q161–Q167)

Dahulukan ringkasan, periode, tarif, realisasi, tambahan, penyesuaian, penalti, rekonsiliasi, draf dan persetujuan. Lanjutkan invoice, pembayaran, piutang, sengketa dan riwayat sesuai [ADR 0035](../../docs/adr/0035-penggajian-dan-penagihan.md). Versikan metode, tarif, tanggal efektif, satuan dan pembulatan untuk nilai bulanan tetap, per personel, shift, jam, hari, pekerjaan diterima atau gabungan.

P0. Ganti asumsi Senin–Jumat pada Billing dengan kontrak dan amandemen efektif, kebutuhan kontraktual, jadwal terbit, kehadiran terverifikasi, interval aktual, BKO sah, lembur yang dapat ditagihkan, tambahan disetujui, SLA diperiksa dan koreksi resmi. Telusuri setiap nominal simulasi ke formula, tarif, kontrak, penugasan dan persetujuan. Pisahkan dasar, tambahan personel dan layanan, lembur, pengurangan, penalti serta pajak sesuai konfigurasi tervalidasi.

Verifikasi realisasi operasional, rekonsiliasi kontrak, minta konfirmasi klien jika wajib, lalu pemeriksaan Finance, persetujuan internal independen, penerbitan dan pemantauan pembayaran. Larang persetujuan akhir sendiri. Revisi dan periksa ulang perubahan nominal setelah persetujuan.

Pantau tagihan terbit, pembayaran termasuk sebagian, saldo belum jatuh tempo dan keterlambatan 1–30, 31–60, 61–90 serta lebih dari 90 hari. Rekonsiliasi keberatan dan riwayat perubahan. Nilai sengketa bagian dari saldo terkait.

### Penutupan dan analitik (Q168–Q171)

Pisahkan periode, tenggat, pemeriksaan dan penguncian payroll organisasi, billing per kontrak dan laporan operasional. Status bergerak dari Terbuka ke Dalam rekonsiliasi, Menunggu persetujuan, Disetujui dan Terkunci. Setelah terkunci gunakan pembukaan kembali dengan persetujuan, revisi resmi atau penyesuaian periode berikutnya bila diizinkan. Simpan versi lama, alasan, pelaku, waktu, dampak dan penyetuju.

Rekonsiliasi jadwal dengan kehadiran, kehadiran dan BKO dengan payroll, kontrak dengan realisasi, realisasi dengan billing serta billing dengan pembayaran. Jelaskan selisih yang sah. Setelah validasi finansial, sediakan analitik Direktur dan Finance untuk pendapatan per klien dan lokasi, biaya personel, lembur, BKO dan operasi, margin kontrak, risiko kerugian, tren serta anggaran dibanding realisasi. Tandai estimasi dan bedakan margin kontribusi dari laba bersih bila data biaya belum lengkap.

## Keputusan putaran 9 — Kesiapan teknis produksi

Semua angka di bawah adalah sasaran desain. Catat hasil pengukuran dan bukti kelulusan per versi dan lingkungan sebelum mengaktifkan fitur.

### Infrastruktur (Q172–Q175)

Pertahankan Next.js BFF untuk web dan FastAPI untuk mobile di belakang reverse proxy dengan perlindungan WAF. Gunakan PostgreSQL dengan PostGIS, Redis, penyimpanan objek privat, worker, monitoring dan backup. Pisahkan database, penyimpanan, kredensial, domain dan konfigurasi untuk pengembangan, pengujian otomatis, staging, produksi dan pemulihan bencana. Gunakan data sintetis untuk pengujian.

Uji ulang setiap kenaikan tahap dari pilot 500 karyawan ke 2.000, 5.000, 10.000 lalu 25.000–50.000. Pisahkan antrean berdasarkan prioritas untuk Excel/PDF, rekap berfoto, impor massal, payroll, billing, notifikasi, penjadwalan otomatis, pencadangan, pembersihan dan rekonsiliasi. Lindungi kapasitas absensi dan SOS dari pekerjaan berat.

### Keamanan dan privasi (Q176–Q183)

Wajibkan HTTPS, rahasia di luar kode sumber, validasi input dan otorisasi backend per peran, organisasi, lokasi dan tindakan. Batasi laju login dan operasi berisiko. Validasi jenis, ukuran dan isi unggahan. Batasi akses bukti privat. Terapkan header keamanan, pemindaian dependensi otomatis dan audit sensitif. Tambahkan RLS bertahap sesuai [ADR 0036](../../docs/adr/0036-isolasi-berlapis.md).

Ikuti ADR 0024 untuk dua faktor web dan passkey Super Admin. Usulan awal yang disepakati untuk sesi web adalah batas tidak aktif 30 menit, maksimum 12 jam dan verifikasi ulang tindakan sensitif dalam lima menit. Sediakan daftar perangkat, keluar dari semua perangkat, evaluasi ulang sesi terkait perubahan kewenangan dan pemberitahuan login baru. Mode layar monitoring sepanjang shift terbatas dan membutuhkan autentikasi ulang untuk administrasi.

Pisahkan pengaju dan penyetuju untuk perubahan kewenangan administratif sensitif, pemulihan akun istimewa, pembukaan periode terkunci, finalisasi payroll dan tagihan, ekspor massal sensitif, pemulihan database produksi serta perubahan konfigurasi keamanan kritis. Jalur darurat terkontrol memerlukan audit dan peninjauan setelah kejadian.

Pusat keamanan meliputi ringkasan, sesi, perangkat, autentikasi dua faktor, peringatan, riwayat login, perubahan hak, pemeriksaan akses, pemulihan dan audit. Batasi admin organisasi pada lingkupnya dan informasi global pada admin platform berwenang.

P0 sebelum aktivasi biometrik mencakup validasi akurasi dengan data uji sah, kesalahan penerimaan dan penolakan, deteksi penyajian palsu, variasi perangkat dan pencahayaan, evaluasi privasi, persetujuan penggunaan data, pengujian penghapusan dan jalur alternatif saat gagal. Pertahankan jalur nonbiometrik yang disetujui hingga seluruh syarat terpenuhi.

Terapkan maksimum 90 hari untuk foto bukti kehadiran. Tetapkan aturan terpisah untuk template biometrik, GPS, kepegawaian, payroll, penagihan, audit, ekspor sementara dan cadangan. Cakup penghapusan, pengecualian penyimpanan resmi, verifikasi dan salinan cadangan. Petugas privasi berwenang mengelola inventaris kategori, tujuan, persetujuan, permintaan akses, koreksi dan penghapusan, retensi, riwayat penghapusan dan insiden data. Wajibkan peninjauan hukum sebelum kebijakan final.

### Performa (Q184–Q187)

| Pengukuran | Sasaran awal |
|---|---:|
| Dashboard dapat digunakan | ≤ 3 detik |
| Pergantian menu umum | ≤ 2 detik |
| Pencarian karyawan dan filter tabel | ≤ 1 detik |
| Pembacaan API umum p95 | ≤ 1 detik |
| Penyimpanan transaksi umum p95 | ≤ 2 detik |
| Absensi dengan verifikasi p95 | ≤ 5 detik |
| Penerimaan SOS di dashboard | ≤ 5 detik |
| Penerimaan permintaan ekspor | ≤ 2 detik |

Catat jaringan, ukuran data, jumlah pengguna dan batas pengukuran. Uji di staging terisolasi dengan data sintetis pada kondisi normal, pergantian shift, lonjakan dan beban berkepanjangan. Sasaran penuh mencakup 10.000 karyawan, 500 lokasi, 100 klien, 200 pengguna dashboard dan 100 pengguna portal bersamaan, 1.000 absensi per lima menit dengan lonjakan 2.000, 500 perangkat sinkronisasi luring serentak, impor 5.000 baris dan rekap bulanan 10.000 karyawan.

Gunakan profil query untuk meninjau indeks, query lambat dan berulang, paginasi server, pool koneksi, agregasi, transaksi bersamaan, pengarsipan serta pertumbuhan. Terapkan partisi bila terbukti perlu. Cache struktur organisasi, lokasi, template, konfigurasi layanan, ringkasan, statistik historis dan referensi laporan sesuai organisasi, lingkup, filter dan perubahan konfigurasi. Validasi otorisasi serta transaksi penting terhadap kondisi terkini.

### Pencadangan dan pemulihan (Q188–Q191)

Gunakan strategi 3-2-1, enkripsi dan perlindungan terhadap perubahan atau penghapusan tanpa wewenang. Cadangkan PostgreSQL harian dengan arsip WAL berkelanjutan, lindungi objek bukti melalui replikasi atau backup, simpan konfigurasi setiap perubahan resmi dan otomatisasi salinan terpisah. Periksa setiap siklus. Uji pemulihan bulanan dan simulasi menyeluruh tiap tiga bulan. Pertahankan pembatasan ADR 0027.

| Komponen | Batas kehilangan data (RPO) | Waktu pemulihan (RTO) |
|---|---|---|
| Transaksi dan kehadiran | 5 menit | 60 menit |
| Bukti operasional | 15 menit | 2 jam |
| Dashboard | Mengikuti sumber | 60 menit |
| Laporan historis | 24 jam | 4 jam |
| Payroll dan Billing | 5 menit | 2 jam |

Buktikan target melalui simulasi dan tinjau biaya serta kapasitas. Ikuti [ADR 0028](../../docs/adr/0028-pemulihan-database.md). Dari dashboard, minta pemulihan, periksa wewenang dan persetujuan independen, masuk pemeliharaan, hentikan penulisan, cadangkan sebelum pemulihan, pulihkan ke database terpisah, verifikasi integritas, minta persetujuan peralihan, aktifkan dan periksa kembali. Simpan audit di luar database yang dipulihkan.

Gunakan kehadiran luring sesuai kebijakan saat koneksi putus. Hentikan transaksi yang tidak dapat dijamin saat database gagal dan batasi operasi bergantung Redis saat terganggu. Antrekan foto dengan aman, pertahankan pekerjaan laporan dan tampilkan status, ulangi notifikasi dengan kanal alternatif, arahkan kegagalan biometrik ke pengecualian terkontrol serta tandai data dashboard tertinggal. Cegah transaksi ganda setelah pulih.

### Monitoring (Q192–Q194)

Super Admin melihat status API, PostgreSQL, Redis, penyimpanan objek, worker notifikasi dan laporan, cadangan, kapasitas disk, tingkat kesalahan dan p95 dengan histori, waktu pemeriksaan, dependensi dan tindakan sesuai akses.

Ambang awal yang dapat disesuaikan meliputi CPU atau memori di atas 85% selama 10 menit, penyimpanan di atas 80% dan kritis di atas 90%, galat API di atas 1% atau p95 di atas dua detik selama lima menit serta sertifikat HTTPS H-30. Segera laporkan kegagalan backup, database tidak tersedia atau gangguan antrean SOS. Beri tahu tim terkait lewat kanal independen saat gangguan utama.

Pisahkan log teknis, audit bisnis dan keamanan. Telusuri ID permintaan dan korelasi, waktu, organisasi terkait, modul, durasi, hasil, kategori kesalahan serta percobaan ulang. Kecualikan informasi pribadi sensitif, token, kata sandi dan biometrik mentah.

### Rilis (Q195–Q200)

Urutan CI/CD meliputi lint dan pemeriksaan tipe, pengujian unit dan integrasi, pemeriksaan keamanan dan dependensi, build, staging, uji menyeluruh, persetujuan produksi, deployment, uji fungsi inti dan monitoring. Hentikan rilis jika pemeriksaan wajib gagal.

Gunakan versi, catatan rilis, aktivasi per modul, migrasi teruji, peluncuran bertahap, pemeriksaan kesehatan, rollback dan kompatibilitas API dengan mobile yang didukung. Hindari gangguan pergantian shift dan kerusakan riwayat. Siapkan pemulihan khusus untuk migrasi sulit dibalik.

Wajibkan uji unit, integrasi, menyeluruh, otorisasi, isolasi organisasi, regresi, beban, pemulihan, sinkronisasi luring dan migrasi. Cakup kondisi normal, kegagalan, konkurensi dan kasus batas pada jalur kritis.

Target internal ketersediaan per 30 hari adalah 99,5% pilot, 99,9% produksi awal dan 99,95% skala besar. Tunggu bukti kemampuan sebelum komitmen SLA eksternal.

Mode pemeliharaan mencakup jadwal, pemberitahuan awal, pembatasan per modul, hanya baca, pembatasan transaksi, pesan mobile, sinkronisasi tertunda, pemeriksaan pascapemeliharaan dan riwayat. Pertahankan kehadiran dan komunikasi darurat jika memungkinkan. Siapkan prosedur alternatif saat terdampak.

**Q200 — Syarat rilis.** Nol kesalahan kritis terbuka, masalah isolasi data dan masalah keamanan kritis. Seluruh jalur bisnis kritis lulus. Beban memenuhi sasaran tahap rilis. Backup terverifikasi, simulasi pemulihan berhasil, monitoring aktif, peringatan teruji, migrasi dan rollback teruji, dokumentasi tersedia, UAT disetujui, fitur preview dinonaktifkan atau dibatasi dan validasi biometrik lulus jika digunakan. Nonaktifkan modul yang gagal hingga perbaikan dan verifikasi ulang berhasil.

## Keputusan putaran 10 — Rencana implementasi

### Q201–Q207 · Strategi
Tingkatkan aplikasi yang ada bertahap. Pertahankan FastAPI, Next.js, Flutter, PostgreSQL, PostGIS, Redis, riwayat dan kompatibilitas. Audit sebelum mengubah kode. Ikuti [roadmap](roadmap.md) untuk prioritas, fase, lingkup minimum dan urutan layanan. Periksa setiap rute menurut [audit fitur](feature-audit.md) dan tautkan pekerjaan lama sebelum membuka tiket baru.

### Q208–Q212 · Pengalaman pengguna
Pertahankan identitas visual. Seragamkan warna, tipografi, jarak, kepadatan, navigasi sesuai hak, header tabel tetap, filter, panel detail dan validasi. Uji desktop, tablet, mobile, keyboard serta pembaca layar. Kelompokkan sidebar menjadi Ringkasan, Operasional (kehadiran, jadwal, BKO, masalah, persetujuan), Layanan, Sumber Daya Manusia, Organisasi, Klien & Kontrak, Keuangan, Laporan, Administrasi dan Sistem. Pertahankan URL lama melalui pengalihan sah.

Tabel mendukung pencarian, filter gabungan dan reset, pengurutan, paginasi server 10/25/50/100, kolom tersimpan, seleksi massal dan ekspor sesuai izin, detail, URL tanpa data sensitif dan kartu adaptif bila relevan. Bedakan memuat, tersedia, kosong, pencarian tanpa hasil, gagal, akses ditolak, tertinggal, gangguan sebagian, menyimpan, berhasil dan konflik. Jangan tampilkan data contoh saat gagal. Personalisasi P2 meliputi favorit, halaman awal, lokasi, filter, urutan widget, kolom, kepadatan, preferensi notifikasi dan bahasa Indonesia bawaan. Pertahankan peringatan kritis dan kewajiban keamanan.

### Q213–Q216 · Pengelolaan pekerjaan
Mulai dari [master plan](master-plan.md). Satu tiket Markdown per tujuan terukur dengan status triage resmi, prioritas, tujuan, kondisi, masalah, lingkup dan batas, dependensi, file, aturan domain, akses, penerimaan, pengujian, risiko, rollback dan bukti. Pisahkan kelulusan implementasi dari kesiapan produksi sesuai [kriteria penerimaan](acceptance-criteria.md).

### Q217–Q220 · UAT dan peluncuran
Uji setiap peran sesuai [strategi pengujian](testing-strategy.md). Lanjutkan dari data sintetis dan staging ke pilot satu organisasi di 1–2 lokasi, 5–10 lokasi, hingga 500 karyawan lalu produksi awal hingga 2.000 dan perluasan berdasarkan evaluasi. Observasi minimal 14 hari dan satu siklus paralel masing-masing untuk payroll nominal dan billing saat diaktifkan. Bandingkan dengan prosedur lama, jelaskan selisih dan minta persetujuan penanggung jawab. Perpanjang observasi jika ada dampak pada kehadiran, kompensasi atau tagihan. Ikuti [checklist](production-checklist.md) per modul dari audit hingga monitoring setelah peluncuran.
