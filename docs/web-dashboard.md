# Dashboard web Smart Attendance

## Peringatan dan aktivitas di Ringkasan

Saat dimuat terpisah, bagian `live` mengirim peringatan shift dan kehadiran,
sedangkan `queue` mengirim peringatan pengajuan tertunda dan aktivitas ditolak.
Ringkasan mengurutkan gabungan keduanya berdasarkan tingkat keparahan, lalu
waktu paling awal (`oldest_at`), dan menampilkan maksimal 20 peringatan.
Tautan aktivitas ditolak membawa cakupan organisasi, lokasi, layanan dan
periode. Filter `rejected_activity=true` di `/attendance/records` memilih
catatan yang memiliki aktivitas ditolak menurut waktu lokal lokasi, termasuk
jika catatan akhirnya diterima. Tiap catatan muncul sekali walaupun beberapa
aktivitasnya ditolak. Tanggal historis tidak menampilkan peringatan.

Untuk tanggal historis, aktivitas berakhir sebelum pukul 00.00 hari berikutnya
di zona waktu masing-masing lokasi. Saat berpindah halaman, daftar menampilkan
indikator pemuatan. Jika jumlah halaman berkurang, daftar kembali ke halaman
terakhir yang tersedia.

## Rincian shift di Ringkasan

Pada bagian `live` dari `GET /api/v1/admin/dashboard/summary`, server menerapkan
`roster_status` sebelum membagi hasil menjadi halaman berisi maksimal 50 baris.
`roster_page` dimulai dari 1. `roster_pages` mengikuti hasil pilihan, sedangkan
angka pada tombol status tetap mencakup seluruh penugasan untuk tanggal bertugas.

- `scheduled` (bawaan) dan filter status harian hanya mencakup tanggal bertugas yang dipilih.
- `running` mencakup shift yang masih berjalan, termasuk shift yang mulai kemarin.
- `not_checked_in_overdue` mengikuti aturan toleransi yang sama dengan peringatan.
  Kedua pilihan shift berjalan kosong untuk tanggal historis.
- Peringatan kekurangan personel menampilkan kebutuhan, jumlah terisi, dan
  kekurangan per lini layanan di lokasi terkait. Slot kosong bisa belum memiliki petugas.
- Jika `roster_details_allowed` bernilai `false`, server mengirim daftar kosong dan
  nol halaman. Hak melihat nama diperiksa terpisah. Nama yang disamarkan tampil sebagai **Petugas**.

Pemilihan status dan halaman hanya memuat ulang bagian `live`. Jika jumlah
halaman berkurang, daftar kembali ke halaman terakhir yang tersedia. Perubahan
cakupan atau tanggal menutup rincian dan mengembalikan pilihan ke **Terjadwal** halaman 1.

## Keputusan desain putaran 1

Target desain berikut disepakati pada 21 Desember 2026. Implementasi masih perlu diverifikasi terhadap target ini.

> **Status tab Ringkasan (24 Desember 2026):** Keputusan putaran 1–3 telah diimplementasikan pada `/dashboard` dan `GET /api/v1/admin/dashboard/summary`: perhitungan domain di backend (lihat [ADR 0002](adr/0002-denominator-pemenuhan-shift-berjalan.md)), agregasi `minimum_people` per shift/tujuan dengan fallback shift terjadwal dan izin yang tidak mengurangi kebutuhan, waktu lokasi per `Office.timezone` termasuk penanda perbedaan tanggal bertugas, 8 KPI (4 utama + 4 pendukung), blok peringatan dari sinyal yang tersedia (termasuk toleransi check-in dan aktivitas ditolak), status akhir hari untuk tanggal historis, peta dan tabel lokasi, filter persisten di URL/`localStorage`, pembaruan bertingkat 30/60/300 detik melalui `sections`, paginasi `roster_rows`, pembatasan peringatan, dan penyembunyian nama petugas tanpa `employees.read`. Fixture e2e telah diselaraskan. Keputusan putaran 4–6 masih menjadi target desain.
>
> **Status navigasi Lokasi operasional (24 Desember 2026):** Entri **Lokasi operasional** dan **Site & Client** disatukan menjadi satu entri **Lokasi operasional** di grup Organisasi (`/offices`) dengan cakupan `offices.read` + `super_admin`/`hr_admin`/`office_admin`/`auditor`; `/site-client` di-redirect ke `/offices`. Satu form mengelola field lokasi, klien, dan kontrak layanan via `/api/v1/site-clients`, dengan status lokasi dan status kontrak yang independen. Istilah **Klien** dan **Kontrak layanan** dicatat di [GLOSSARY.md](../GLOSSARY.md).
>
> **Status kontrak Kehadiran & Shift (28 Desember 2026):** [ADR 0013](adr/0013-kontrak-tampilan-kehadiran-dan-shift.md) telah diimplementasikan pada tampilan `/attendance/live` dan `GET /api/v1/admin/dashboard/summary`: satu tampilan dengan blok **Shift berjalan** dari ringkasan dan tabel **Catatan absensi** dari `/attendance/records`, label "Live Attendance" dipensiunkan, tabel bersifat hanya baca dengan rujukan ke alur persetujuan terpisah, status verifikasi ringkas dihitung backend, `belum_check_in` mencakup seluruh shift berjalan tanpa catatan masuk dengan subset `belum_check_in_melewati_toleransi`, alokasi slot memerhatikan `destination_id`, filter `office_id` membatasi detail lokasi/peringatan, dan sinyal SOS/patroli/cleaning berada di luar kontrak ini (`unavailable_signals: []`).
>
> **Status tab Divisi & Jabatan (28 Desember 2026):** Halaman `/structure` memakai satu entri navigasi dengan tab `?tab=departments|positions`, kartu data master, pencarian nama/kode, filter status, paginasi server, dialog buat/edit, dan perubahan status aktif/nonaktif; `departments.read` atau `positions.read` membuka halaman ini, sementara penulisan tetap `departments.write`/`positions.write` untuk Super Admin dan HR. Usulan putaran 3–6 di bawah (menu `Divisi` dan `Jabatan` terpisah, tabel TanStack, side-panel edit, ekspor, aksi massal, dan konfirmasi hapus) tetap menjadi **target desain/backlog**, bukan perilaku saat ini. Istilah **Organisasi**, **Divisi**, dan **Jabatan** dicatat di [GLOSSARY.md](../GLOSSARY.md).
>
> **Template shift per lokasi operasional** mengikuti [ADR 0019](adr/0019-template-shift-per-lokasi.md). Ikuti [panduan migrasi](shift-site-migration.md) sebelum aktivasi. Halaman `/shift-templates` menyediakan pemilih organisasi, pencarian lokasi, **Semua Lokasi**, daftar peninjauan template lama, dan penyalinan massal dengan pratinjau konflik kode. Kode unik di setiap lokasi dan lokasi pemilik terkunci. Penugasan langsung tersedia di tab lokasi kerja pada profil karyawan. Pencarian/filter status/pengurutan/paginasi ditangani server, peran baca yang diizinkan dapat mengakses tanpa kontrol tulis, dan `employee`/`client_viewer` ditolak. Tampilan memakai tabel desktop dan kartu ponsel tanpa metrik jumlah karyawan; buat/duplikat memakai dialog, ubah memakai panel samping, arsip memerlukan konfirmasi, formulir kotor meminta konfirmasi, dan pilihan toleransi eksplisit antara mengikuti kebijakan absensi atau toleransi khusus. Backend menegakkan siklus hidup `active` ↔ `inactive` → `archived` (terminal), validasi kode/jam/istirahat/toleransi, serta penguncian kode, jam, istirahat, dan toleransi saat template dirujuk data operasional (hanya nama dan status yang dapat berubah, ditampilkan lewat ringkasan referensi di `GET /api/v1/admin/shifts/{id}`). Istilah **Template shift** dicatat di [GLOSSARY.md](../GLOSSARY.md).

1. Sesuaikan ringkasan dengan tugas pengguna. Super Admin memantau organisasi yang dapat diakses, HR Admin menangani kehadiran dan pengajuan, Operations Manager memantau pemenuhan dan kinerja lokasi, Supervisor atau Danru memantau anggota dan shift berjalan, dan klien melihat kinerja sesuai kontrak. Profil ini tidak menambah hak akses. Server tetap menentukan cakupan data dan tindakan. [Portal klien](CLIENT_PORTAL.md) tetap hanya baca.
2. Dalam 10 detik pertama, pengguna operasional harus dapat menemukan lokasi yang kekurangan personel, masalah kehadiran, dan tindakan berikutnya.
3. Utamakan [pemenuhan shift](../GLOSSARY.md). Tampilkan kehadiran terhadap karyawan aktif sebagai indikator terpisah. Bedakan hari libur, shift yang belum mulai, dan ketidakhadiran.
4. Sediakan ringkasan dan filter per layanan. Security mencakup kehadiran, patroli, checkpoint, dan insiden. Cleaning Service mencakup kehadiran, penyelesaian pekerjaan, dan inspeksi. Manpower Supply mencakup kehadiran, penempatan, dan penggantian personel. HR menangani izin, sakit, cuti, lembur, dan persetujuan lintas layanan.
5. Tinjau halaman utama terlebih dahulu, lalu navigasi, filter global, tabel, grafik, dan konsistensi halaman turunan.
6. Gunakan tampilan ringkas dengan sidebar yang dapat diciutkan, warna status konsisten, mode terang dan gelap, serta tata letak responsif untuk desktop, tablet, dan ponsel.

## Keputusan desain putaran 2

Disepakati pada 21 Desember 2026. Ketentuan berikut merupakan target desain.

7. Urutan awal halaman adalah filter perusahaan, lokasi, layanan dan tanggal, kemudian peringatan kritis, kartu KPI, pemantauan lokasi, tren kehadiran, kinerja layanan, antrean persetujuan, dan aktivitas terbaru. Sesuaikan prioritas dengan peran pengguna.
8. Sediakan delapan kartu dengan akses ke rincian sesuai kewenangan pengguna. Kartu mencakup karyawan aktif, terjadwal hari ini, hadir, terlambat, izin/sakit/cuti, belum check-in, kekurangan personel, dan pemenuhan shift berjalan. Petugas terlambat yang sudah masuk termasuk dalam jumlah hadir.
9. Hitung pemenuhan untuk shift yang sedang berjalan menurut waktu lokasi, termasuk shift malam yang dimulai kemarin. Sajikan shift mendatang terpisah. Pada pukul 09.00, jika 95 dari 100 kebutuhan shift pagi terisi dan ada 140 penugasan mendatang, tampilkan 95%.
10. Izin yang sah tidak mengurangi kebutuhan lokasi. Jika 18 dari 20 kebutuhan terisi dan dua petugas izin, tampilkan 90% dan kekurangan dua personel sampai pengganti hadir. Pisahkan penilaian disiplin dari pemenuhan operasional.
11. Peringatan memuat lokasi, waktu, penanggung jawab dan tindakan yang diizinkan. Kritis mencakup pos kosong, kekurangan personel dan keadaan darurat. Tinggi mencakup check-in melewati toleransi dan patroli terlewat. Sedang mencakup pengajuan tertunda dan pekerjaan belum selesai. Informasi mencakup pergantian shift dan pengumuman. Tandai masalah yang sudah ditangani sebagai selesai.
12. Tampilkan kejadian darurat segera melalui event. Perbarui kehadiran dan kekurangan personel setiap 30 detik, patroli, cleaning dan pengajuan setiap 60 detik, serta grafik historis setiap 5 menit. Tampilkan waktu pembaruan terakhir dan indikator kegagalan.
13. Sediakan peta interaktif dan tabel dengan akses ke rincian lokasi sesuai hak pengguna. Gunakan hijau untuk terpenuhi, kuning untuk perlu perhatian, merah untuk kekurangan dan abu-abu untuk lokasi tanpa shift aktif.

## Keputusan desain putaran 3

Disepakati pada 21 Desember 2026. Susunan ini mencakup usulan modul baru. Persetujuan desain tidak mengaktifkan fitur pratinjau atau memberikan izin baru.

14. Kelompokkan menu berdasarkan fungsi sesuai tabel di bawah. Tampilkan hanya tujuan yang tersedia dan diizinkan.
15. Batasi navigasi hingga dua tingkat. Sediakan ikon dan label, mode ikon saja, submenu lipat, penanda halaman aktif, pencarian menu dan jumlah pekerjaan tertunda. Ingat kondisi terakhir sidebar dan gunakan panel geser pada ponsel.
16. Bilah atas memuat jalur halaman, pencarian karyawan, lokasi dan menu, pemilih perusahaan, filter lokasi, notifikasi, pilihan tema, serta profil dengan pengelolaan perangkat dan opsi keluar. Pertahankan pilihan perusahaan dan lokasi antarhalaman yang mendukungnya.
17. Gunakan profil tanggung jawab di bawah untuk merancang tampilan. Server memeriksa hak melihat, membuat, mengubah, menghapus, menyetujui dan mengekspor secara terpisah sesuai lingkup pengguna.
18. Pengguna dapat mengurutkan widget, menyembunyikan widget opsional, memilih lokasi awal, menyimpan filter favorit, mengatur kepadatan tabel dan memulihkan tampilan awal. Informasi wajib dan peringatan kritis tetap terlihat bagi penanggung jawab.
19. Sediakan tindakan cepat sesuai izin. HR menambah karyawan, admin operasional membuat jadwal, koordinator mencari pengganti atau BKO, atasan meninjau pengajuan, Danru atau supervisor menangani insiden, dan pengguna berizin mengekspor laporan.
20. Gunakan bahasa Indonesia sebagai bahasa utama dan bahasa Inggris sebagai pilihan. Seragamkan istilah. Contoh format lokal adalah 21 Desember 2026, 14.30 WIB, 1.250, 98,50% dan Rp1.250.000. Gunakan jam 24 jam dan zona waktu lokasi (WIB, WITA atau WIT).

### Struktur menu sasaran

| Menu | Submenu |
|---|---|
| Dashboard | Ringkasan, Live Monitoring, Alerts |
| Organisasi | Perusahaan, Lokasi, Divisi, Jabatan |
| Karyawan | Data Karyawan, Penempatan, Biometrik |
| Kehadiran | Shift berjalan & Catatan absensi ([ADR 0013](adr/0013-kontrak-tampilan-kehadiran-dan-shift.md)), Riwayat, Koreksi, Kebijakan |
| Penjadwalan | Jadwal Shift, Template Shift, Roster, BKO |
| Pengajuan | Izin, Sakit, Cuti, Lembur, Persetujuan |
| Security | Pos Jaga, Rute, Checkpoint, Patroli, Insiden |
| Cleaning Service | Area, Penugasan, Checklist, Inspeksi |
| Manpower | Penugasan, Monitoring, Penggantian |
| Klien & Kontrak | Data Klien, Kontrak, Portal Klien |
| Laporan | Monitoring Operasional, Rekap, Tata kelola |
| Administrasi | Pengguna, Hak Akses, Pengumuman, Audit |
| Pengaturan | Sistem, Penyimpanan, Kesehatan Sistem |

### Navigasi Driver

- **Lokasi operasional → Penempatan tim** membuka pemilih jenis jasa. Untuk Sekuriti, Kebersihan dan Tenaga kerja, pilih karyawan lalu buka penugasan di profil. Untuk Driver, HR memilih organisasi, pengemudi, klien, kontrak lokasi dan periode. Tautan lokasi kerja membuka penugasan pada profil yang sama. Peringatan masa berlaku SIM di formulir bersifat informatif.
- **Kehadiran & Shift → Penjadwalan Shift** menggunakan filter jenis jasa. Pilihan Driver menampilkan panel penugasan lokasi dan pengganti bagi pengelola Driver.
- **Karyawan → Administrasi Driver** memuat SIM, perpindahan dan pengaturan HR. **Laporan → Laporan Driver** mengikuti izin laporan Driver.
- **Driver → Monitoring** menyatukan status tim, SOS dan lembur. Kendaraan di administrasi serta perjalanan di monitoring hanya tersedia dalam mode lama. Portal Driver berada di **Klien & layanan** untuk pengguna klien yang berhak.
- Tautan lama tetap tersedia sesuai izin. Dashboard Driver mengarahkan pengguna ke Monitoring.

### Filter klien pada monitoring

Kedua halaman dimulai dengan **Semua klien**. Pilihan klien mengikuti cakupan akses pengguna dan dikirim ke server sebagai `client_id`. Hapus pilihan untuk melihat kembali data yang tidak terkait dengan kontrak klien.

- **Driver** menggunakan penempatan aktif untuk tim dan SOS, serta kontrak asal untuk absensi, lembur, order, perjalanan dan dokumen. Jika ada SOS aktif di luar pilihan, klik **Lihat semua klien** untuk menanganinya.
- **Patroli** menggunakan kontrak sekuriti di lokasi pada tanggal tugas, termasuk untuk scan setelah tengah malam. Perubahan klien mengatur ulang lokasi dan shift. Rekap dan ekspor mengikuti filter yang sama. Satu putaran bisa muncul untuk beberapa klien jika kontrak mereka mencakup lokasi dan tanggal yang sama. Tampilan semua klien tetap menghitung putaran itu sekali.

### Profil tanggung jawab

| Profil | Lingkup sasaran |
|---|---|
| Super Admin | Seluruh modul dalam kewenangannya |
| HR Admin | Karyawan, kehadiran, pengajuan dan laporan |
| Operations Manager | Pemantauan dan pengelolaan operasional |
| Office Admin | Administrasi lokasi penugasan |
| Koordinator Lapangan | Lokasi binaan |
| Supervisor | Tim dan area tanggung jawab |
| Danru | Regu, shift, patroli dan insiden |
| Auditor | Pemeriksaan data dan audit sesuai izin |
| Client | Pemantauan hanya baca sesuai kontrak |
| Employee | Data pribadi dan pengajuan sendiri |

## Keputusan desain putaran 4

Disepakati pada 21 Desember 2026. Spesifikasi ini menjadi acuan desain untuk seluruh modul.

21. Gunakan biru utama `#2563EB`, sidebar `#0F172A`, latar `#F8FAFC`, kartu `#FFFFFF` dan teks utama `#0F172A` pada tema terang. Warna status dasar adalah hijau `#059669` untuk sukses, jingga `#D97706` untuk peringatan, merah `#DC2626` untuk bahaya dan biru `#0284C7` untuk informasi. Sertakan teks atau ikon agar status tetap terbaca tanpa warna.
22. Gunakan Inter dengan judul halaman 24–28 px semibold, judul bagian 18 px semibold, angka KPI 28–32 px bold, isi tabel 14 px dan keterangan 12–13 px. Gunakan ikon Lucide, jarak kelipatan 4 px, radius kartu 12 px, radius tombol 8 px dan bayangan lembut.
23. Utamakan pemenuhan shift berjalan, kekurangan personel, hadir dan belum check-in. Tampilkan maksimal empat KPI utama pada layar awal desktop dan tiga pada ponsel. KPI pendukung mencakup total karyawan aktif, terjadwal hari ini, terlambat dan izin/sakit/cuti. Setiap kartu memuat angka, ikon, periode, perbandingan yang relevan dan akses rincian.
24. Gunakan grafik garis untuk tren kehadiran, batang horizontal untuk perbandingan lokasi, donat untuk distribusi status, bilah progres untuk pemenuhan, peta panas untuk pola keterlambatan, batang berkelompok untuk kinerja layanan dan peta interaktif untuk lokasi. Sediakan filter periode, keterangan titik data, rincian dan alternatif tabel.
25. Tabel utama mendukung pencarian, filter lanjutan, pengurutan kolom relevan, kepala tabel tetap, 10/25/50/100 baris per halaman, pilihan kolom, kepadatan ringkas atau nyaman, tindakan massal sesuai izin, ekspor Excel/CSV/PDF sesuai kebutuhan, label status dan panel rincian. Server menangani pencarian, filter, pengurutan dan pembagian halaman untuk data besar.
26. Gunakan dialog untuk tambah data sederhana dan konfirmasi penghapusan, panel samping untuk edit, halaman khusus untuk detail karyawan dan formulir bertahap untuk pendaftaran kompleks. Tampilkan notifikasi setelah berhasil, validasi dekat kolom, kerangka saat memuat, tindakan saat kosong, opsi coba lagi saat gagal dan peringatan sebelum meninggalkan perubahan yang belum disimpan.
27. Pada lebar minimal 1440 px gunakan sidebar penuh dan empat kolom KPI. Pada 1024–1439 px gunakan sidebar fleksibel. Pada 768–1023 px gunakan sidebar ringkas dan dua kolom KPI. Di bawah 768 px gunakan panel geser, kartu ringkas dan navigasi bawah berisi Beranda, Kehadiran, Operasional, Notifikasi dan Menu sesuai izin.
28. Setiap perusahaan dapat menyesuaikan logo, nama, warna utama, ikon tab browser, logo laporan dan identitas portal klien. Pertahankan struktur aplikasi bersama.

## Keputusan desain putaran 5

Disepakati pada 21 Desember 2026. Ini adalah alur sasaran. Kewenangan BKO yang berlaku saat ini berbeda dan belum berubah.

29. Pantau kekurangan per lokasi, layanan, pos dan shift. Periksa kesiapan 30 menit sebelum mulai, kirim pengingat 15 menit sebelumnya dan tampilkan petugas yang belum check-in saat mulai. Jika belum tertangani, beri tahu Danru setelah 10 menit, Korlap setelah 15 menit, lalu Manajer Operasional dan HR setelah 30 menit. Atur batas waktu per lokasi dan izinkan eskalasi langsung untuk pos kritis yang kosong.
30. Saring kandidat berdasarkan ketersediaan, kompetensi, sertifikasi, benturan jadwal serta ketentuan kerja dan istirahat. Utamakan cadangan di lokasi yang sama, kemudian lokasi terdekat, dengan mempertimbangkan beban tugas tambahan terendah. Pejabat berwenang mengambil keputusan akhir.
31. Setelah kekurangan terdeteksi, Danru atau Korlap memilih kandidat dari rekomendasi. Setelah persetujuan, beri tahu kandidat dan minta konfirmasi. Jika permintaan ditolak atau kandidat tidak tersedia, kembali ke pemilihan. Buat penugasan setelah kandidat bersedia. Perbarui pemenuhan hanya setelah check-in valid dan tutup kekurangan jika seluruh kebutuhan terkait terpenuhi.
32. Bedakan [BKO pengganti dan tambahan](../GLOSSARY.md). Pertahankan riwayat asli dan hitung kebutuhan yang digantikan hanya sekali. Catat urgensi darurat dan penugasan lintas lokasi secara terpisah dari jenis BKO.
33. Danru mengajukan dan merekomendasikan, Korlap memvalidasi kebutuhan dan kandidat, supervisor menyetujui penggantian dalam lokasi, sedangkan Manajer Operasional menyetujui lintas lokasi dan tambahan. HR memverifikasi administrasi dan dampak penggajian. Super Admin dapat melakukan override dengan alasan dan audit. Larang persetujuan sendiri. Sediakan prosedur khusus darurat yang tercatat.
34. Gunakan sumber data bersama dan cegah transaksi ganda. Check-in memperbarui kehadiran, roster dan dashboard. Izin disetujui memperbarui jadwal, kebutuhan pengganti dan dashboard. BKO disetujui dan dikonfirmasi memperbarui roster, penugasan dan notifikasi. Kehadiran BKO memperbarui pemenuhan dan rekap. Patroli terlewat dan cleaning belum selesai memicu peringatan serta pembaruan monitoring, checklist terkait dan evaluasi. Lembur disetujui memperbarui rekap dan data payroll. Insiden darurat memicu pemantauan, eskalasi dan pelaporan.
35. Sediakan notifikasi dalam aplikasi untuk semua pemberitahuan, push untuk petugas lapangan, WhatsApp Business API untuk peringatan penting dan darurat, email untuk laporan resmi, notifikasi browser untuk desktop serta suara untuk keadaan darurat. Aktifkan kanal eksternal setelah integrasi dan konfigurasi tersedia. Catat status pengiriman dan tindak lanjut.
36. Sediakan Command Center 24 jam untuk TV kantor dengan layar penuh, peta lokasi sesuai izin, pemenuhan terkini, lokasi bermasalah, patroli, cleaning, SOS, aktivitas terbaru, rotasi otomatis, status koneksi, waktu pembaruan dan mode privasi yang menyembunyikan data pribadi.
37. Catat pelaku, waktu, lokasi, perubahan sebelum dan sesudah, alasan, penyetuju serta referensi transaksi untuk tindakan penting. Riwayat audit hanya dapat dibaca pengguna berwenang dan tidak dapat diedit melalui dashboard.

## Keputusan desain putaran 6

Disepakati pada 21 Desember 2026. Ini merupakan kebutuhan pelaporan. Belum ada pengiriman atau penjadwalan yang diaktifkan.

Status desain menurut ADR 0003–0005 dan [spesifikasi tampilan Laporan](laporan-web.md). Rekap sudah mendukung CSV. Excel, PDF dan cetak masuk rencana bertahap. PNG, pengiriman terjadwal dan pembuat laporan khusus belum dijadwalkan. Daftar di bawah merekam kebutuhan awal. Untuk butir 44, ADR 0005 menetapkan bulan kalender sebagai bawaan organisasi. Siklus 26–25 tetap menjadi pilihan konfigurasi.

38. Sediakan ringkasan Direksi dan Manajemen sesuai lingkup akses. Tampilkan jumlah personel, status aktif, personel masuk dan keluar, kehadiran, keterlambatan, alpa, pemenuhan, kekurangan, BKO, kepatuhan patroli, insiden, penyelesaian cleaning, inspeksi, klien, lokasi, kontrak aktif dan mendekati akhir, peringkat, tren dan lokasi bermasalah.
39. Satukan laporan dalam satu katalog sesuai izin. Cakup kehadiran harian, mingguan, bulanan dan per personel, disiplin termasuk pulang awal, shift, roster, libur, BKO, pengajuan hingga realisasi lembur, patroli, checkpoint, insiden, SOS, checklist, aktivitas cleaning, inspeksi, penempatan dan pemenuhan manpower, turnover, mutasi, masa kerja, perbandingan lokasi, laporan kontrak klien serta audit pengguna dan perubahan data.
40. Gunakan [nilai performa lokasi](../GLOSSARY.md) berskala 0–100. Bobot awal yang dapat dikonfigurasi adalah pemenuhan personel 30%, kehadiran 20%, kedisiplinan 15%, penyelesaian pekerjaan 20%, penanganan insiden 10% dan kelengkapan laporan 5%. Gunakan indikator relevan per layanan dan tandai data yang belum tersedia.
41. Kategori nilai adalah Sangat baik (Excellent) mulai 95, Baik (Good) dari 85 hingga di bawah 95, Perlu perhatian (Fair) dari 75 hingga di bawah 85, Perlu perbaikan (Poor) dari 60 hingga di bawah 75 dan Kritis (Critical) di bawah 60. Sediakan rincian hitungan, penyebab penurunan dan rekomendasi tindakan.
42. Sediakan Excel untuk pengolahan dan payroll, PDF untuk laporan resmi, CSV untuk integrasi, cetak langsung serta PNG untuk grafik. Laporan resmi dapat memuat logo, periode, nomor dokumen, lokasi, waktu pembuatan dan area pengesahan.
43. Jadwal awal mencakup kehadiran setiap hari pukul 08.00, kekurangan saat pergantian shift, operasional harian pukul 23.59, evaluasi Senin pukul 08.00, rekap payroll tanggal 26, laporan manajemen tanggal 1 dan laporan klien sesuai kontrak. Jadwal, zona waktu, format, penerima dan kanal dapat diatur. Pengiriman eksternal memerlukan konfigurasi dan persetujuan.
44. Periode payroll awal berjalan dari tanggal 26 bulan sebelumnya hingga tanggal 25 bulan berjalan. Dukung bulan kalender dan periode khusus klien atau lokasi. Validasi kehadiran, BKO, lembur, izin dan alpa sebelum finalisasi. Kunci setelah persetujuan dan wajibkan otorisasi serta audit untuk pembukaan kembali.
45. Smart Insights menggunakan aturan dan statistik yang dapat diperiksa untuk menemukan perubahan kehadiran, kekurangan berulang, tren BKO, keterlambatan berulang dan kepatuhan patroli di bawah target. Tautkan setiap temuan ke data sumber sesuai izin.
46. Pembuat laporan khusus memungkinkan pengguna memilih sumber dan kolom berizin, filter, periode, pengelompokan, total, rata-rata dan persentase. Dukung penyimpanan dan pembagian templat sesuai hak akses, penjadwalan dan ekspor.

## Penyegaran visual dashboard

30 Desember 2026. Ketentuan ini memperbarui token warna dan tipografi pada
butir 21–22 untuk halaman Ringkasan dan kerangka portal bersama; semantik,
prioritas informasi, serta perilaku produk lainnya tetap berlaku.

- Arah visual adalah papan kendali operasional lapangan, bukan dasbor SaaS
  generik: tinta pinus `#0E211D`, latar kertas mineral `#F2F3EE`, panel putih
  datar bergaris 1 px, jade `#0C6B58` sebagai aksi/sehat utama, amber sinyal
  `#E9A100` untuk perhatian, bata `#C0392B` untuk risiko kritis, dan biru baja
  `#2B6F8A` untuk informasi.
- Gunakan Barlow untuk isi/UI dan Barlow Condensed untuk judul halaman, judul
  bagian, serta angka KPI. Sudut panel 3–4 px tanpa bayangan mengambang.
- Konsentrasikan penekanan visual pada pita KPI terintegrasi dan konsol gelap
  cakupan shift berjalan. Peta, tabel, tren, antrean, dan aktivitas tetap
  tenang dan mudah dipindai. Status selalu memakai teks atau ikon selain warna.
