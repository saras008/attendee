# Fase 4 · Publikasi, penggantian, tukar shift dan lembur

Basis 0bab090 dengan perubahan lokal. Koordinator meninjau integrasi bersama agen Attendance, Shifts dan Signals. Seluruh pengujian basis data menggunakan data sintetis pada PostGIS sementara melalui scripts/test-isolated.sh. Pilot dan produksi ditahan.

## 42 · Keputusan publikasi dan respons per shift

[Persetujuan](../../../app/schedules/services/team_workflow.py) · [Kekurangan](../../../tests/test_matrix_shortage.py) · [Respons](../../../tests/test_shift_responses.py) · [Revisi](../../../tests/test_matrix_simulation.py) · [Tampilan web](<../../../frontend/src/app/(portal)/schedules/publication-responses.tsx>) · [Migrasi](../../../tests/test_shortage_upgrade.py)

Sebelumnya kekurangan hanya muncul sebagai peringatan. Target kritis yang belum terpenuhi menahan publikasi. Untuk target biasa, pengaju mencatat alasan. Pemeriksa HR berbeda dalam lingkup lokasi memutuskan setelah pemeriksaan ulang. Peran HR yang sudah ada menjadi pemeriksa karena profil operasional tiket 03 masih usulan. Tindak lanjut menggunakan catatan pengecualian yang disetujui beserta salinan jumlah dan lokasi kekurangan. Draf baru tidak menutup tindak lanjut versi terbit.

Publikasi membuat pemberitahuan dalam transaksi. Pengiriman ke perangkat eksternal belum diuji. Respons disimpan per versi sel dan template. Status menunggu tidak mengubah absensi. Migrasi 0111 menyimpan respons, 0112 menambahkan rincian kekurangan dan waktu penutupan. Uji naik, turun dan naik ulang 0112 mempertahankan persetujuan lama serta menolak penurunan versi bila ada rincian keputusan. Jika terjadi regresi, tahan penerbitan dan pertahankan catatan keputusan serta versi terbit terakhir.

## 43 · Pengganti dan tambahan

[Kandidat](../../../app/roster/candidates.py) · [Pengajuan](../../../app/roster/bko_api.py) · [Uji persetujuan](../../../tests/test_bko_requests.py) · [Uji prioritas](../../../tests/test_bko_candidates.py) · [Panel BKO](<../../../frontend/src/app/(portal)/schedules/bko-panel.tsx>)

Penggantian sebelum absensi mewarisi slot asal. Tambahan membuat satu kebutuhan pada ringkasan berjalan. Jika belum ada target, roster sudah memasukkan tambahan tersebut. Pengajuan menunggu keputusan belum mengisi slot. Template untuk pengajuan aktif dikunci. Prioritas berasal dari daftar cadangan lokasi yang diatur HR, penempatan utama, kalender terbit dan draf, kompetensi, perjalanan, beban mingguan dan jadwal roster. Kandidat lintas lokasi memerlukan lingkup asal dan tujuan. BKO Driver tetap mengikuti jalur kontrak Driver.

Migrasi 0114 menyimpan keputusan per tahap di luar roster. Persetujuan lintas lokasi mengikuti urutan asal dan tujuan. Potensi lembur menambah tahap HR. Jalur darurat menyimpan alasan, waktu respons, pemberitahuan dan tinjauan setelah tugas. Pemberitahuan diantrekan dalam transaksi. Jika dampak berubah, ajukan ulang sebelum aktivasi. Jika terjadi regresi, tahan aktivasi dan pertahankan riwayat pengajuan serta tugas yang sudah berjalan.

## 45 · Tukar shift

[Validasi dan penerbitan](../../../app/schedules/swap_api.py) · [Uji pertukaran](../../../tests/test_shift_swaps.py) · [Pemeriksaan web](<../../../frontend/src/app/(portal)/schedules/swap-review.tsx>) · [Uji alur web](<../../../frontend/src/app/(portal)/schedules/team-workflows.test.tsx>)

Personel memilih shift sendiri dan mengusulkan rekan menggunakan nomor karyawan. Rekan memilih shift balasan. Pengaju mengonfirmasi pasangan yang tepat sebelum supervisor memutuskan. Lingkup awal adalah satu minggu, tim, layanan dan lokasi utama yang sama. Pertukaran yang sudah terkait roster atau memerlukan pengecualian jam ditahan untuk pemeriksaan terpisah. Migrasi 0115 menyimpan status dan versi acuan. Perubahan versi, bentrok atau perubahan tim membatalkan usulan tanpa mengganti jadwal lama. Hentikan keputusan jika ditemukan ketidaksesuaian dan buat revisi terotorisasi untuk jadwal yang sudah terbit.

## 44 · Pergantian saat tugas berjalan

[Serah terima](../../../app/roster/relief_api.py) · [Ringkasan berjalan](../../../app/phase6/relief_coverage.py) · [Uji interval](../../../tests/test_shift_relief.py) · [Uji ringkasan](../../../tests/test_relief_coverage.py) · [Editor](<../../../frontend/src/app/(portal)/schedules/relief-editor.tsx>)

Setelah masuk, petugas asal mempertahankan penugasannya. Penugasan penerima mengikuti pos, tanggal tugas dan akhir shift yang sama. RosterHandover menghubungkan keduanya. Tidak diperlukan tabel baru. Ringkasan berjalan menggabungkan interval yang terhubung dalam lingkup pembaca. Laporan individu tetap menyimpan dua riwayat. Pada pukul 12.00 hingga 13.00, bila A sudah keluar dan B belum masuk, kebutuhan satu dan terisi nol. Bila serah terima bertumpang tindih, kebutuhan dan pengisian tetap satu. Penerima harus masuk dan menerima serah terima. Penugasan terkait dilindungi dari penggantian biasa selama proses berjalan. Pertahankan kedua riwayat saat meninjau sengketa. Alur ini dibatasi pada tim dan lokasi yang sama. Driver mengikuti pemeriksaan kontraknya sendiri.

## 46 · Bukti kerja dan keputusan lembur

[Dasar hitung](../../../app/phase6/overtime_evidence.py) · [Pengujian](../../../tests/test_overtime_evidence.py) · [Keputusan Driver](../../../app/phase6/driver_overtime.py) · [Regresi Driver](../../../tests/test_driver_reviews.py) · [Uji web](<../../../frontend/src/app/(portal)/reports/overtime.test.tsx>)

Ambang 30 menit menetapkan kelayakan atas keseluruhan tambahan 45 menit. Keputusan 40 menit hanya mengalirkan 40 menit ke penggajian. Perubahan waktu, lokasi, penugasan, durasi, istirahat atau kelayakan memerlukan pemeriksaan ulang. Interval absensi yang bertabrakan ditahan dari jumlah kerja dan penggajian sampai direkonsiliasi. Jejak mentah dipertahankan. Koreksi tidak boleh mengaktifkan persetujuan atas dasar yang berbeda.

Migrasi 0116 menambahkan salinan dasar keputusan. Persetujuan lama tanpa salinan tersebut harus diperiksa dan diajukan ulang sebelum dipakai untuk penggajian. Siapkan inventaris keputusan lama, pemilik tinjauan dan waktu rekonsiliasi sebelum aktivasi. Jangan mengisi salinan historis dari catatan terkini. Jika ditemukan selisih, tahan penggajian terkait dan pertahankan keputusan serta bukti asli. Penggajian eksternal tidak dijalankan.

Simulasi biaya memerlukan izin laporan penggajian. Tarif per jam dimasukkan untuk sesi berjalan dan tidak disimpan. Hasil simulasi tidak menetapkan tarif kontrak atau nilai pembayaran. Uji Driver yang menyiapkan lembur sintetis juga mengisi durasi kerja agar menit yang disetujui tidak melebihi waktu kerja aktual.

## Catatan verifikasi

- 31 Desember 2026 · [Rangkaian web](<../../../frontend/src/app/(portal)/schedules/page.test.tsx>) lulus 300 uji Vitest. TypeScript dan ESLint terfokus lulus. Terdapat 54 uji terfokus jadwal dan laporan pada putaran terakhir. API web menggunakan data simulasi.
- [Flutter](../../../mobile/test/features/home/shift_responses_test.dart) lulus tiga uji untuk respons dan pertukaran. Analisis berkas terfokus lulus. Belum ada verifikasi notifikasi pada perangkat fisik.
- Publikasi 18/20, kalender dan simulasi lulus lima uji. Regresi publikasi, pergantian versi, mobile dan matriks lulus 17 uji. Uji integrasi tambahan memastikan respons menunggu sebelum konfirmasi dan respons tetap melekat pada versi terbit selama revisi.
- Lima uji gabungan memeriksa migrasi 0111, 0112, 0114 dan 0115, cakupan lokasi cadangan, prioritas kandidat, satu tambahan BKO dan kebutuhan pos yang bersamaan. Migrasi 0113 untuk antrean perangkat berasal dari pekerjaan lain di ruang kerja. Uji DDL berlangsung pada skema sementara, bukan salinan basis data produksi.
- Dua uji BKO awal memeriksa penggantian dengan template yang diarsipkan, tambahan, otorisasi, bentrok, darurat, tinjauan dan pemberitahuan. Tiga uji pertukaran awal mencakup penerbitan dan invalidasi. Tiga uji serah terima awal mencakup jeda, tumpang tindih serta penerimaan yang sudah ada.
- Angka per rangkaian mencakup uji yang dijalankan kembali. Peringatan dependensi FastAPI TestClient dan pytest-asyncio dicatat. Pengujian beban produksi, penerapan migrasi di lingkungan pengguna, pembayaran dan pengiriman eksternal berada di luar verifikasi ini.
- Uji ulang tiga kasus tukar shift lulus setelah pemeriksaan patroli. Tiga uji serah terima lulus dan kasus jeda diulang setelah perlindungan mutasi dan BKO. Penggantian setelah tengah malam mempertahankan tanggal tugas semula.
- Delapan belas uji lembur dan penggajian lulus pada test_overtime_evidence, test_attendance_units, pemeriksaan kewenangan keputusan laporan, penutupan periode dan ambang kebijakan. [Rincian laporan](<../../../frontend/src/app/(portal)/reports/operations.tsx>) menampilkan rencana, aktual, tambahan, kelayakan, pengajuan, keputusan dan sisa tanpa persetujuan.
- Laporan Driver, pengajuan ulang setelah perubahan jam, jalur HR pengganti, verifikasi kontrak dan perpindahan lokasi diuji terpisah. Empat kasus Driver akhir lulus setelah perbaikan data sintetis yang sebelumnya menyatakan 30 menit lembur untuk sesi berdurasi beberapa detik. Uji migrasi 0116 mempertahankan nilai keputusan lama tanpa membuat bukti baru. Penurunan versi ditolak bila ada salinan keputusan.
- Uji akses BKO tambahan memastikan Korlap hanya melihat lokasi yang diberikan, ketua regu hanya melihat tim sendiri dan personel hanya melihat penugasannya. Uji ulang persetujuan BKO, template arsip dan laporan Driver lulus. Kasus [laporan beberapa tugas](../../../tests/test_reports_api.py) memakai tanggal setempat saat tugas ketiga dimulai serta tanggal laporan yang sesuai untuk melewati batas tahun.
