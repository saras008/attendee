# Kriteria penerimaan

## Definisi selesai

Untuk setiap tiket, cocokkan implementasi dengan keputusan sumber. Periksa validasi server, otorisasi dan batas organisasi serta lokasi. Sertakan migrasi Alembic untuk perubahan skema, penanganan kegagalan, uji terfokus dan regresi, pemeriksaan UI jika berubah, dokumentasi, risiko tersisa dan tautan hasil uji. Catat alasan untuk syarat yang tidak berlaku. Gunakan data sintetis. Kelulusan produksi terpisah mengikuti Q200.

| Tiket | Contoh hasil wajib |
|---|---|
| [01 · Validasi inventaris dan tiket lama](issues/01-audit.md) | Tautan tinjauan yang sudah diperbaiki ditandai dengan bukti regresi, tanpa tiket perbaikan ganda |
| [02 · Uji batas akses gabungan](issues/02-scope.md) | Supervisor A dan auditor B tidak bisa menulis di B atau membaca organisasi C melalui URL langsung |
| [03 · Tambahkan profil kewenangan baru](issues/03-roles.md) | Profil tanpa izin ekspor melihat angka agregat tetapi unduh ditolak dan perubahan akses terlihat di pratinjau |
| [04 · Buktikan isolasi baris PostgreSQL](issues/04-rls.md) | Koneksi yang dipakai ulang antarorganisasi tidak membawa konteks lama dan worker sah tetap berfungsi |
| [05 · Perluas RLS per kelompok data](issues/05-rlswave.md) | Setiap tabel punya bukti isolasi atau pengecualian terdokumentasi dan rollback teruji |
| [06 · Pastikan autentikasi dan sesi aman](issues/06-auth.md) | Sesi monitor tidak dapat membuka administrasi tanpa verifikasi baru dan logout seluruh perangkat membatalkan sesi |
| [07 · Satukan pusat keamanan](issues/07-security.md) | Admin organisasi hanya melihat kejadian dalam lingkupnya dan dapat melacak tindakan terkait |
| [08 · Pisahkan pengaju dan penyetuju](issues/08-dual.md) | Dua peran pada akun yang sama tetap gagal menyetujui permintaan sendiri dan perubahan membatalkan persetujuan |
| [09 · Telusuri tindakan sensitif](issues/09-logs.md) | Ekspor lintas lingkup yang ditolak tercatat tanpa isi dokumen atau token |
| [10 · Tetapkan retensi per kategori](issues/10-privacy.md) | Setiap kelas termasuk GPS, audit, biometrik dan backup punya keputusan tertulis sebelum diaktifkan |
| [11 · Verifikasi pembersihan data](issues/11-prune.md) | Foto melewati batas yang berlaku dibersihkan, kegagalan tercatat dan pengecualian sah dipertahankan |
| [12 · Kelola permintaan privasi](issues/12-requests.md) | Permintaan dengan penahanan resmi masuk pemeriksaan dan tidak menghapus data otomatis |
| [13 · Pastikan jalur perangkat pilot](issues/13-device.md) | Perangkat dicabut tidak dapat mengirim ulang sesi dan petugas baru dapat menggunakan jalur pilot yang disahkan |
| [14 · Validasi sebelum aktivasi biometrik](issues/14-bio.md) | Tanpa persetujuan tertulis fitur tetap mati dan jalur nonbiometrik sah lulus uji |
| [15 · Satukan desain dan navigasi](issues/15-nav.md) | Pengguna tanpa akses tidak melihat menu dan pengalihan lama mempertahankan konteks yang sah |
| [16 · Seragamkan tabel dan kondisi halaman](issues/16-table.md) | Filter kosong berbeda dari galat dan konflik simpan tidak menimpa perubahan pengguna lain |
| [17 · Simpan preferensi dashboard](issues/17-prefs.md) | Pencabutan lokasi menghapus pilihan yang tidak sah dan alarm kritis tetap tampak |
| [18 · Pisahkan struktur dan pengawasan](issues/18-org.md) | Siklus atasan A ke B ke A ditolak dan promosi tidak membuka hak sensitif |
| [19 · Jaga identitas dan status karyawan](issues/19-people.md) | Nama serupa memicu tinjauan tanpa penggabungan dan Super Admin tidak melihat kontak pribadi |
| [20 · Samakan validasi akun](issues/20-account.md) | Personel berhenti dan lokasi nonaktif ditolak konsisten, pengulangan batch tidak membuat akun ganda |
| [21 · Impor karyawan dengan pratinjau](issues/21-import.md) | Unggah ulang hanya baris gagal tidak mengubah baris sukses sebelumnya |
| [22 · Versikan penempatan dan mutasi](issues/22-placement.md) | Mutasi 1 April mempertahankan riwayat Maret dan tidak menghasilkan dua penempatan utama aktif |
| [23 · Kelola kompetensi dan kedaluwarsa](issues/23-skill.md) | SIM yang kedaluwarsa memblokir tugas wajib SIM tanpa mengungkap nomor dokumen ke klien |
| [24 · Batasi pelimpahan sementara](issues/24-delegate.md) | Setelah batas akhir akses hilang, pelimpahan berantai dan persetujuan sendiri ditolak |
| [25 · Tinjau akses efektif](issues/25-access.md) | Mutasi tidak menyisakan akses lokasi lama tanpa dasar pemberian lain yang sah |
| [26 · Verifikasi kesiapan bekerja](issues/26-join.md) | Identitas lama dipertahankan tanpa memulihkan peran lama atau menggandakan masa kerja |
| [27 · Cabut akses pada waktu berhenti](issues/27-exit.md) | Kegagalan pengalihan tugas tidak menunda pencabutan akses atau menghapus riwayat |
| [28 · Selaraskan catatan per penugasan](issues/28-attendance.md) | Dua shift berurutan menghasilkan dua catatan satu personel dan shift malam tetap pada tanggal awal |
| [29 · Validasi kebijakan efektif](issues/29-policy.md) | Perubahan kebijakan tengah shift tidak mengubah hasil lama dan izin tidak menghasilkan alpa |
| [30 · Lengkapi tampilan Kehadiran](issues/30-detail.md) | Sel dua shift membuka kedua penugasan tanpa menampilkan skor internal atau foto tanpa izin |
| [31 · Prioritaskan pengecualian](issues/31-exception.md) | Gangguan GPS satu lokasi menghasilkan pemeriksaan teknis tanpa sanksi otomatis |
| [32 · Tinjau dan koreksi di web](issues/32-review.md) | Supervisor melengkapi pulang kosong dengan bukti, perubahan waktu tercatat membutuhkan HR independen |
| [33 · Proses gangguan bersama](issues/33-bulk.md) | Batch 150 kasus melewati konflik identitas untuk tinjauan individual dan merinci hasil |
| [34 · Pulihkan sinkronisasi absensi](issues/34-sync.md) | Pengiriman ulang setelah koneksi putus menghasilkan satu catatan, lewat 24 jam masuk jalur manual |
| [35 · Terima klarifikasi personel](issues/35-clarify.md) | Klarifikasi periode terkunci membuka proses revisi tanpa mengubah hasil final |
| [36 · Validasi izin dan cuti lintas periode](issues/36-leave.md) | Cuti lintas tahun dialokasikan sesuai periode dan kebutuhan lokasi tidak berkurang |
| [37 · Pisahkan penghambat penutupan](issues/37-reconcile.md) | Jam pulang hilang memblokir periode terdampak dan resolusi sah menghapus penghambat |
| [38 · Amankan matriks dan publikasi](issues/38-matrix.md) | Perubahan draf membatalkan persetujuan sementara mobile tetap melihat versi terbit |
| [39 · Sunting kalender draf](issues/39-calendar.md) | Membatalkan tempel mengembalikan sel dan jam draf tanpa mengubah jadwal terbit |
| [40 · Validasi rotasi dan jendela tugas](issues/40-rotation.md) | Shift malam yang bertabrakan dengan jadwal esok ditolak dan hari libur tetap kosong |
| [41 · Simulasikan penjadwalan otomatis](issues/41-auto.md) | Jika kandidat sah kurang, tampilkan posisi kosong dan alasan tanpa menerbitkan otomatis |
| [42 · Kendalikan publikasi kurang personel](issues/42-publish.md) | 18 dari 20 memerlukan persetujuan dan tindak lanjut, tidak merespons tidak berarti mangkir |
| [43 · Bedakan BKO pengganti dan tambahan](issues/43-bko.md) | Pengganti tidak meningkatkan kebutuhan, tambahan menaikkan satu dan kandidat bentrok ditolak |
| [44 · Catat pergantian tengah shift](issues/44-handover.md) | A selesai 12.00 dan B mulai 13.00 menghasilkan kekosongan satu jam tanpa menimpa A |
| [45 · Kelola tukar shift mobile](issues/45-swap.md) | Bentrok baru sebelum persetujuan membatalkan pertukaran dan jadwal lama tetap sah |
| [46 · Pisahkan realisasi dan keputusan lembur](issues/46-overtime.md) | Tambahan 45 menit dengan ambang 30 mempertahankan 45 menit dan hanya persetujuan masuk payroll |
| [47 · Tunjukkan kesegaran tiap bagian](issues/47-dash.md) | Dua kegagalan kehadiran tetap diperingatkan walau tren berhasil dan lokasi berubah tidak mewarisi data lama |
| [48 · Hitung kebutuhan berjalan per slot](issues/48-coverage.md) | Dua izin dari sepuluh dengan delapan hadir memberi 80%, pengganti sah mengembalikan 100% |
| [49 · Tindak lanjuti masalah operasional](issues/49-case.md) | Kekurangan yang sama tidak menghasilkan tiket ganda dan tanpa respons 15 menit diteruskan satu kali |
| [50 · Kirim notifikasi penting](issues/50-notify.md) | Pemberitahuan gagal tampak dan percobaan ulang tidak menggandakan penerimaan masalah |
| [51 · Atur kanal eksternal](issues/51-channel.md) | Kanal nonaktif tidak mengirim apa pun dan penerima yang dicabut tidak mendapat rekap |
| [52 · Petakan status lokasi](issues/52-map.md) | Lokasi tanpa shift berbeda dari data gagal dan tidak ada pelacakan kontinu personel |
| [53 · Siapkan ringkasan per shift](issues/53-digest.md) | Shift 22.00–06.00 menghasilkan tiga ringkasan unik dalam satu penugasan |
| [54 · Batasi dashboard per layanan](issues/54-service.md) | Akun Cleaning tidak melihat atau mengambil data Security dan sumber belum aktif tidak tampil nol |
| [55 · Pantau kehadiran di pos](issues/55-post.md) | Petugas hadir di lokasi tanpa konfirmasi wajib belum menutup kekurangan pos |
| [56 · Verifikasi patroli per putaran](issues/56-patrol.md) | Pergantian petugas tidak menggandakan checkpoint atau menghilangkan pemindai pertama |
| [57 · Serahkan pos dan buku mutasi](issues/57-book.md) | Pengganti datang sebelum akhir shift dapat menerima, pengganti terlambat memicu eskalasi |
| [58 · Kelola kunjungan lokasi](issues/58-guest.md) | Daftar darurat hanya berisi tamu aktif dan data kedaluwarsa ditangani sesuai retensi |
| [59 · Terbitkan laporan insiden](issues/59-incident.md) | Revisi laporan menyimpan versi terdahulu dan catatan investigasi tidak tampil pada portal |
| [60 · Verifikasi SOS hingga respons](issues/60-sos.md) | Gangguan satu kanal terlihat, SOS diterima dashboard dalam lima detik dan penyelesaian beralasan tercatat |
| [61 · Pantau pelaksanaan Cleaning per area](issues/61-clean.md) | Dua pelaksanaan berurutan tidak saling menimpa dan tugas malam tetap dapat dibuka |
| [62 · Tutup siklus inspeksi](issues/62-inspect.md) | Nilai tinggi dengan satu item kritis gagal tetap memicu pekerjaan ulang dan bukti lama tersimpan |
| [63 · Pantau bahan dan peralatan](issues/63-material.md) | Pengulangan kiriman pemakaian tidak mengurangi stok dua kali dan ambang memicu peringatan |
| [64 · Verifikasi QR dan bukti area](issues/64-qr.md) | Perangkat uji mengenali QR sah, menolak area lain dan mengirim bukti luring sekali |
| [65 · Pisahkan mode Driver dan kapasitas](issues/65-driver.md) | Sepuluh posisi dengan sembilan terisi dan satu sakit menunjukkan satu kosong dan delapan hadir tanpa data perjalanan |
| [66 · Verifikasi hari kerja Driver](issues/66-duty.md) | Standby siap kerja dihitung sekali dan kontrak berakhir tidak memberhentikan personel |
| [67 · Selaraskan sumber rekap dan filter](issues/67-report.md) | Mutasi setelah periode tidak memindahkan rekap dan dua shift satu hari tidak menggandakan personel |
| [68 · Pisahkan penguncian periode](issues/68-period.md) | Revisi payroll tanggal 21–20 tidak membuka billing bulan kalender atau menimpa versi awal |
| [69 · Pertahankan kontrak dan tanggal efektif](issues/69-contract.md) | Kontrak mendatang belum aktif, perubahan 20 ke 25 per April mempertahankan Maret dan ID kontrak |
| [70 · Pisahkan akun PIC dari karyawan](issues/70-pic.md) | PIC lokasi A tidak dapat membaca lokasi B dan permintaan peran baru menunggu verifikasi admin |
| [71 · Pisahkan aktivasi fitur produksi](issues/71-flags.md) | Menyalakan portal hanya baca tidak membuka Billing atau rute preview lain |
| [72 · Kelola akhir kontrak](issues/72-renew.md) | Hari setelah berakhir menolak monitoring langsung dan setelah masa penyelesaian akses lama ditutup |
| [73 · Buka portal agregat bertahap](issues/73-portal.md) | Dua klien pada lokasi sama hanya melihat agregat masing-masing tanpa akses foto langsung |
| [74 · Verifikasi kelulusan Driver outsourcing](issues/74-drivergate.md) | Organisasi kontrol tidak berubah dan pengalihan ditahan jika ada transaksi lama atau pemeriksaan gagal |
| [75 · Ukur hasil Manpower terverifikasi](issues/75-manpower.md) | 950 dilaporkan dengan 10 ditolak dari target 1000 menghasilkan 94 persen setelah sisanya diterima |
| [76 · Hitung nilai performa lokasi](issues/76-score.md) | Bobot tidak berjumlah 100 ditolak dan indikator hilang tidak dianggap kinerja nol |
| [77 · Satukan pengaduan lintas layanan](issues/77-complaint.md) | Pembukaan kembali mempertahankan kronologi dan komentar internal tetap tersembunyi |
| [78 · Rekonsiliasi SLA berbasis kontrak](issues/78-sla.md) | Satu slot 12 jam dengan jeda satu jam menghasilkan 91,67 persen meski pergantian sempat tumpang tindih |
| [79 · Tampilkan risiko SLA](issues/79-forecast.md) | Ketiadaan dasar proyeksi tidak mengubah nilai historis atau menghasilkan penalti |
| [80 · Kelola permintaan layanan](issues/80-request.md) | Tambahan berbiaya tidak menghasilkan jadwal sebelum otorisasi kedua pihak |
| [81 · Sediakan pengaduan dan evaluasi mandiri](issues/81-feedback.md) | PIC tidak dapat mengubah tiket kontrak lain dan nilai rendah tidak menghasilkan sanksi |
| [82 · Terbitkan dokumen dan konfirmasi klien](issues/82-documents.md) | Tanpa respons klien laporan tidak disahkan otomatis dan penolakan beralasan membuka revisi |
| [83 · Ganti asumsi hari kerja Billing](issues/83-billbase.md) | Shift Minggu sah dihitung, OFF Senin tidak dianggap alpa dan BKO pengganti tidak otomatis ditagihkan |
| [84 · Simulasikan draf tagihan](issues/84-billing.md) | Satu kejadian tidak mengurangi dua kali dan setiap nominal tertaut ke dasar hitung |
| [85 · Sahkan dan terbitkan tagihan](issues/85-invoice.md) | Perubahan nominal menuntut revisi baru dan tidak mengganti tagihan terbit diam-diam |
| [86 · Kelola keberatan dan tampilan tagihan](issues/86-dispute.md) | Tagihan draf dan margin internal tersembunyi dan revisi menjaga nomor referensi keberatan |
| [87 · Verifikasi ekspor resmi](issues/87-export.md) | Pencabutan izin setelah ekspor dibuat menolak unduhan meski berkas belum kedaluwarsa |
| [88 · Isolasi lingkungan dan konfigurasi](issues/88-env.md) | Pemeriksaan awal menolak target dev atau produksi untuk fixture destruktif dan rahasia tidak masuk log |
| [89 · Isolasi antrean prioritas](issues/89-worker.md) | Ekspor besar bersamaan tidak menghambat penerimaan SOS dan pekerjaan terputus aman diulang |
| [90 · Jadwalkan distribusi laporan](issues/90-scheduled.md) | Pengiriman berulang tidak menggandakan rekap dan rekap berfoto tetap mengikuti jalur manual |
| [91 · Verifikasi rekap berfoto ADR 0026](issues/91-photo.md) | Pemilihan campuran tidak memasukkan data kontrak tanpa izin ke ringkasan atau arsip |
| [92 · Terbitkan rekap siap payroll](issues/92-payready.md) | Tiga jam tambahan dan dua disetujui menyisakan satu jam untuk ditinjau sebelum finalisasi |
| [93 · Versikan struktur penggajian](issues/93-rates.md) | Dua aturan efektif yang berbenturan menghentikan hitung dengan alasan |
| [94 · Simulasikan nominal dan kompensasi BKO](issues/94-paycalc.md) | Satu BKO tidak menghasilkan honor ganda dan perubahan rekening ditandai |
| [95 · Sahkan payroll secara independen](issues/95-paylock.md) | Perubahan nilai membatalkan persetujuan lama dan pembuat tidak dapat mengesahkan sendiri |
| [96 · Sediakan slip mobile pribadi](issues/96-payslip.md) | Pengguna lain tidak dapat mengunduh slip dan periode draf tidak terlihat |
| [97 · Rekonsiliasi ekspor pembayaran](issues/97-payment.md) | Impor ulang hasil parsial hanya menyisakan transaksi gagal untuk pemeriksaan |
| [98 · Rekonsiliasi piutang](issues/98-receivable.md) | Pembayaran 40 dari 100 dengan sengketa 10 menyisakan saldo 60 termasuk sengketa |
| [99 · Hitung margin per kontrak](issues/99-margin.md) | Data biaya parsial tidak dapat ditampilkan sebagai laba bersih |
| [100 · Periksa konfigurasi rilis](issues/100-hard.md) | Konfigurasi placeholder tidak lolos dan objek privat memerlukan akses berwenang |
| [101 · Pantau dependensi dan peringatan](issues/101-metrics.md) | Worker berhenti ditandai meski API hidup dan peringatan kritis keluar melalui kanal independen |
| [102 · Buktikan pencadangan menyeluruh](issues/102-backup.md) | Pemulihan sampel mencocokkan metadata dan objek dan kegagalan siklus memicu pemberitahuan |
| [103 · Simulasikan pemulihan terisolasi](issues/103-restore.md) | Kegagalan validasi mencegah peralihan dan audit tetap terbaca di luar database hasil pemulihan |
| [104 · Latih gangguan dan pemeliharaan](issues/104-fail.md) | Setelah layanan pulih antrean tidak menggandakan transaksi dan operator mengetahui kanal darurat pengganti |
| [105 · Perluas uji beban dan lonjakan](issues/105-load.md) | Laporan mencantumkan p95, kegagalan dan hitungan unik sebelum serta sesudah lonjakan |
| [106 · Optimalkan query dan cache terukur](issues/106-perf.md) | Beralih organisasi atau mencabut peran tidak mengembalikan cache lama dan p95 diukur ulang |
| [107 · Otomatiskan pemeriksaan rilis](issues/107-pipeline.md) | Kegagalan migrasi atau uji isolasi menghentikan rilis sebelum langkah produksi |
| [108 · Latih rollback versi](issues/108-rollback.md) | Versi mobile yang didukung masih berfungsi setelah pembatalan rilis dan data lama utuh |
| [109 · Ukur ketersediaan layanan](issues/109-slo.md) | Data monitor hilang dilabeli belum cukup dan tidak diklaim sebagai uptime penuh |
| [110 · Verifikasi UAT per peran](issues/110-uat.md) | Semua jalur kritis aktif lulus termasuk penolakan lintas organisasi dan seluruh penghambat ditutup |
| [111 · Evaluasi pilot terbatas](issues/111-pilot.md) | Perbedaan yang belum dijelaskan menghentikan perluasan dan hasil disahkan pemilik operasi |
| [112 · Bandingkan satu periode payroll](issues/112-parallel.md) | Setiap selisih memiliki penjelasan dan persetujuan HR serta Finance sebelum aktivasi nominal |
| [113 · Bandingkan satu periode penagihan](issues/113-parallelbill.md) | Finance menyetujui perbedaan per komponen sebelum aktivasi penagihan |
| [114 · Putuskan kelulusan per modul](issues/114-release.md) | Modul yang gagal tetap nonaktif dan perluasan memiliki keputusan tertulis serta penanggung jawab |

## Pemetaan keputusan

| Keputusan | Tiket |
|---|---|
| Q1 | [01](issues/01-audit.md) |
| Q2 | [02](issues/02-scope.md) |
| Q3 | [105](issues/105-load.md) |
| Q4 | [54](issues/54-service.md) |
| Q5 | [110](issues/110-uat.md) |
| Q6 | [88](issues/88-env.md), [114](issues/114-release.md) |
| Q7 | [47](issues/47-dash.md) |
| Q8 | [47](issues/47-dash.md), [48](issues/48-coverage.md) |
| Q9 | [52](issues/52-map.md) |
| Q10 | [47](issues/47-dash.md), [60](issues/60-sos.md) |
| Q11 | [47](issues/47-dash.md) |
| Q12 | [48](issues/48-coverage.md), [54](issues/54-service.md) |
| Q13 | [49](issues/49-case.md), [60](issues/60-sos.md) |
| Q14 | [49](issues/49-case.md) |
| Q15 | [49](issues/49-case.md) |
| Q16 | [50](issues/50-notify.md), [51](issues/51-channel.md), [60](issues/60-sos.md) |
| Q17 | [47](issues/47-dash.md) |
| Q18 | [53](issues/53-digest.md) |
| Q19 | [28](issues/28-attendance.md), [30](issues/30-detail.md) |
| Q20 | [28](issues/28-attendance.md), [30](issues/30-detail.md) |
| Q21 | [28](issues/28-attendance.md), [30](issues/30-detail.md) |
| Q22 | [28](issues/28-attendance.md), [30](issues/30-detail.md) |
| Q23 | [29](issues/29-policy.md), [31](issues/31-exception.md), [36](issues/36-leave.md) |
| Q24 | [29](issues/29-policy.md), [31](issues/31-exception.md) |
| Q25 | [31](issues/31-exception.md) |
| Q26 | [32](issues/32-review.md) |
| Q27 | [32](issues/32-review.md) |
| Q28 | [32](issues/32-review.md) |
| Q29 | [33](issues/33-bulk.md) |
| Q30 | [34](issues/34-sync.md) |
| Q31 | [36](issues/36-leave.md), [37](issues/37-reconcile.md) |
| Q32 | [35](issues/35-clarify.md) |
| Q33 | [38](issues/38-matrix.md), [39](issues/39-calendar.md) |
| Q34 | [38](issues/38-matrix.md), [39](issues/39-calendar.md) |
| Q35 | [38](issues/38-matrix.md), [39](issues/39-calendar.md) |
| Q36 | [40](issues/40-rotation.md) |
| Q37 | [41](issues/41-auto.md) |
| Q38 | [40](issues/40-rotation.md), [41](issues/41-auto.md) |
| Q39 | [41](issues/41-auto.md) |
| Q40 | [28](issues/28-attendance.md), [38](issues/38-matrix.md), [40](issues/40-rotation.md) |
| Q41 | [38](issues/38-matrix.md), [42](issues/42-publish.md) |
| Q42 | [42](issues/42-publish.md), [48](issues/48-coverage.md), [49](issues/49-case.md) |
| Q43 | [42](issues/42-publish.md), [50](issues/50-notify.md) |
| Q44 | [43](issues/43-bko.md) |
| Q45 | [43](issues/43-bko.md), [48](issues/48-coverage.md) |
| Q46 | [43](issues/43-bko.md) |
| Q47 | [44](issues/44-handover.md) |
| Q48 | [45](issues/45-swap.md) |
| Q49 | [46](issues/46-overtime.md) |
| Q50 | [43](issues/43-bko.md) |
| Q51 | [29](issues/29-policy.md), [32](issues/32-review.md) |
| Q52 | [18](issues/18-org.md) |
| Q53 | [18](issues/18-org.md) |
| Q54 | [18](issues/18-org.md) |
| Q55 | [19](issues/19-people.md) |
| Q56 | [19](issues/19-people.md) |
| Q57 | [19](issues/19-people.md) |
| Q58 | [19](issues/19-people.md), [20](issues/20-account.md) |
| Q59 | [21](issues/21-import.md) |
| Q60 | [22](issues/22-placement.md) |
| Q61 | [22](issues/22-placement.md) |
| Q62 | [22](issues/22-placement.md) |
| Q63 | [23](issues/23-skill.md) |
| Q64 | [23](issues/23-skill.md) |
| Q65 | [18](issues/18-org.md) |
| Q66 | [02](issues/02-scope.md), [03](issues/03-roles.md) |
| Q67 | [02](issues/02-scope.md), [03](issues/03-roles.md), [20](issues/20-account.md) |
| Q68 | [03](issues/03-roles.md), [25](issues/25-access.md) |
| Q69 | [24](issues/24-delegate.md) |
| Q70 | [24](issues/24-delegate.md), [25](issues/25-access.md) |
| Q71 | [13](issues/13-device.md), [20](issues/20-account.md), [26](issues/26-join.md) |
| Q72 | [27](issues/27-exit.md) |
| Q73 | [26](issues/26-join.md) |
| Q74 | [19](issues/19-people.md), [25](issues/25-access.md) |
| Q75 | [09](issues/09-logs.md), [50](issues/50-notify.md) |
| Q76 | [54](issues/54-service.md) |
| Q77 | [54](issues/54-service.md) |
| Q78 | [49](issues/49-case.md), [54](issues/54-service.md) |
| Q79 | [55](issues/55-post.md) |
| Q80 | [55](issues/55-post.md) |
| Q81 | [55](issues/55-post.md) |
| Q82 | [56](issues/56-patrol.md) |
| Q83 | [56](issues/56-patrol.md) |
| Q84 | [56](issues/56-patrol.md) |
| Q85 | [57](issues/57-book.md) |
| Q86 | [57](issues/57-book.md) |
| Q87 | [58](issues/58-guest.md) |
| Q88 | [59](issues/59-incident.md) |
| Q89 | [60](issues/60-sos.md) |
| Q90 | [61](issues/61-clean.md) |
| Q91 | [61](issues/61-clean.md) |
| Q92 | [61](issues/61-clean.md) |
| Q93 | [62](issues/62-inspect.md) |
| Q94 | [62](issues/62-inspect.md) |
| Q95 | [63](issues/63-material.md) |
| Q96 | [64](issues/64-qr.md) |
| Q97 | [65](issues/65-driver.md), [74](issues/74-drivergate.md) |
| Q98 | [65](issues/65-driver.md), [74](issues/74-drivergate.md) |
| Q99 | [65](issues/65-driver.md), [74](issues/74-drivergate.md) |
| Q100 | [66](issues/66-duty.md), [74](issues/74-drivergate.md) |
| Q101 | [66](issues/66-duty.md), [74](issues/74-drivergate.md) |
| Q102 | [75](issues/75-manpower.md) |
| Q103 | [75](issues/75-manpower.md) |
| Q104 | [75](issues/75-manpower.md) |
| Q105 | [75](issues/75-manpower.md) |
| Q106 | [76](issues/76-score.md) |
| Q107 | [77](issues/77-complaint.md) |
| Q108 | [53](issues/53-digest.md), [90](issues/90-scheduled.md) |
| Q109 | [69](issues/69-contract.md) |
| Q110 | [69](issues/69-contract.md) |
| Q111 | [69](issues/69-contract.md) |
| Q112 | [69](issues/69-contract.md) |
| Q113 | [69](issues/69-contract.md) |
| Q114 | [72](issues/72-renew.md) |
| Q115 | [72](issues/72-renew.md) |
| Q116 | [78](issues/78-sla.md) |
| Q117 | [78](issues/78-sla.md) |
| Q118 | [78](issues/78-sla.md) |
| Q119 | [78](issues/78-sla.md) |
| Q120 | [79](issues/79-forecast.md) |
| Q121 | [84](issues/84-billing.md) |
| Q122 | [73](issues/73-portal.md) |
| Q123 | [73](issues/73-portal.md) |
| Q124 | [73](issues/73-portal.md) |
| Q125 | [73](issues/73-portal.md), [91](issues/91-photo.md) |
| Q126 | [73](issues/73-portal.md) |
| Q127 | [70](issues/70-pic.md) |
| Q128 | [70](issues/70-pic.md) |
| Q129 | [70](issues/70-pic.md) |
| Q130 | [72](issues/72-renew.md) |
| Q131 | [80](issues/80-request.md) |
| Q132 | [80](issues/80-request.md) |
| Q133 | [77](issues/77-complaint.md), [81](issues/81-feedback.md) |
| Q134 | [81](issues/81-feedback.md) |
| Q135 | [82](issues/82-documents.md) |
| Q136 | [82](issues/82-documents.md) |
| Q137 | [86](issues/86-dispute.md) |
| Q138 | [86](issues/86-dispute.md) |
| Q139 | [71](issues/71-flags.md) |
| Q140 | [73](issues/73-portal.md) |
| Q141 | [67](issues/67-report.md) |
| Q142 | [67](issues/67-report.md) |
| Q143 | [87](issues/87-export.md), [90](issues/90-scheduled.md) |
| Q144 | [51](issues/51-channel.md), [90](issues/90-scheduled.md) |
| Q145 | [87](issues/87-export.md), [90](issues/90-scheduled.md) |
| Q146 | [28](issues/28-attendance.md), [67](issues/67-report.md) |
| Q147 | [67](issues/67-report.md) |
| Q148 | [91](issues/91-photo.md) |
| Q149 | [37](issues/37-reconcile.md), [68](issues/68-period.md) |
| Q150 | [92](issues/92-payready.md) |
| Q151 | [93](issues/93-rates.md) |
| Q152 | [93](issues/93-rates.md) |
| Q153 | [93](issues/93-rates.md) |
| Q154 | [93](issues/93-rates.md) |
| Q155 | [46](issues/46-overtime.md), [92](issues/92-payready.md), [94](issues/94-paycalc.md) |
| Q156 | [94](issues/94-paycalc.md) |
| Q157 | [94](issues/94-paycalc.md) |
| Q158 | [95](issues/95-paylock.md) |
| Q159 | [96](issues/96-payslip.md) |
| Q160 | [97](issues/97-payment.md) |
| Q161 | [84](issues/84-billing.md), [85](issues/85-invoice.md) |
| Q162 | [84](issues/84-billing.md) |
| Q163 | [83](issues/83-billbase.md) |
| Q164 | [83](issues/83-billbase.md) |
| Q165 | [84](issues/84-billing.md) |
| Q166 | [85](issues/85-invoice.md) |
| Q167 | [98](issues/98-receivable.md) |
| Q168 | [68](issues/68-period.md), [92](issues/92-payready.md) |
| Q169 | [68](issues/68-period.md) |
| Q170 | [68](issues/68-period.md), [83](issues/83-billbase.md) |
| Q171 | [99](issues/99-margin.md) |
| Q172 | [88](issues/88-env.md) |
| Q173 | [88](issues/88-env.md) |
| Q174 | [105](issues/105-load.md) |
| Q175 | [89](issues/89-worker.md) |
| Q176 | [02](issues/02-scope.md), [100](issues/100-hard.md) |
| Q177 | [04](issues/04-rls.md), [05](issues/05-rlswave.md) |
| Q178 | [06](issues/06-auth.md), [13](issues/13-device.md) |
| Q179 | [08](issues/08-dual.md) |
| Q180 | [06](issues/06-auth.md), [07](issues/07-security.md) |
| Q181 | [13](issues/13-device.md), [14](issues/14-bio.md) |
| Q182 | [10](issues/10-privacy.md), [11](issues/11-prune.md) |
| Q183 | [10](issues/10-privacy.md), [12](issues/12-requests.md) |
| Q184 | [105](issues/105-load.md) |
| Q185 | [105](issues/105-load.md) |
| Q186 | [106](issues/106-perf.md) |
| Q187 | [106](issues/106-perf.md) |
| Q188 | [102](issues/102-backup.md) |
| Q189 | [103](issues/103-restore.md) |
| Q190 | [103](issues/103-restore.md) |
| Q191 | [34](issues/34-sync.md), [89](issues/89-worker.md), [104](issues/104-fail.md) |
| Q192 | [101](issues/101-metrics.md) |
| Q193 | [101](issues/101-metrics.md) |
| Q194 | [07](issues/07-security.md), [09](issues/09-logs.md), [101](issues/101-metrics.md) |
| Q195 | [107](issues/107-pipeline.md) |
| Q196 | [107](issues/107-pipeline.md), [108](issues/108-rollback.md) |
| Q197 | [107](issues/107-pipeline.md) |
| Q198 | [109](issues/109-slo.md) |
| Q199 | [104](issues/104-fail.md), [108](issues/108-rollback.md) |
| Q200 | [110](issues/110-uat.md), [114](issues/114-release.md) |
| Q201 | [01](issues/01-audit.md) |
| Q202 | [01](issues/01-audit.md) |
| Q203 | [01](issues/01-audit.md) |
| Q204 | [01](issues/01-audit.md) |
| Q205 | [111](issues/111-pilot.md) |
| Q206 | [36](issues/36-leave.md), [71](issues/71-flags.md), [110](issues/110-uat.md) |
| Q207 | [74](issues/74-drivergate.md), [111](issues/111-pilot.md) |
| Q208 | [15](issues/15-nav.md) |
| Q209 | [15](issues/15-nav.md) |
| Q210 | [16](issues/16-table.md) |
| Q211 | [16](issues/16-table.md) |
| Q212 | [17](issues/17-prefs.md) |
| Q213 | [01](issues/01-audit.md) |
| Q214 | [01](issues/01-audit.md) |
| Q215 | [01](issues/01-audit.md) |
| Q216 | [01](issues/01-audit.md) |
| Q217 | [110](issues/110-uat.md) |
| Q218 | [111](issues/111-pilot.md) |
| Q219 | [111](issues/111-pilot.md), [112](issues/112-parallel.md), [113](issues/113-parallelbill.md) |
| Q220 | [114](issues/114-release.md) |
