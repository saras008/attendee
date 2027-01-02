# Driver outsourcing · audit implementasi dan panduan uji

[Spesifikasi bisnis](driver-outsourcing.md) · [ADR 0023](adr/0023-driver-outsourcing.md)

Status saat ini **uji terbatas dengan data sintetis**. Organisasi lama tetap
memakai alur lama. Peralihan berlaku per organisasi dan memerlukan Super Admin.
Migrasi skema sendiri tidak mengalihkan organisasi. Jangan membuka layanan
produksi sebelum seluruh pemeriksaan P0 selesai.

## Audit dan urutan pengerjaan

| Tahap | Sudah tersedia untuk diuji | Pekerjaan lanjutan dan syarat penerimaan |
| --- | --- | --- |
| 1 · P0 Penempatan | Kebijakan kontrak berversi, kebutuhan dan jumlah terisi per kontrak, supervisor, SIM, larangan cadangan, navigasi mobile, penutupan jalur order dan kendaraan | Uji perpindahan Manpower massal dengan pratinjau dan identitas tetap, template dan pewarisan kebijakan, pembatasan kapasitas dan hitungan unik lintas cabang. Pastikan persetujuan BKO mengikuti kontrak. |
| 2 · P0 Hari kerja | Standby, aktivitas opsional, sinkronisasi aktivitas bertanda tangan, penanda dinas, kerja hari libur, kandidat lembur sebelum dan sesudah shift, pengajuan SIM dan pengingat durasi | Verifikasi perangkat nyata untuk mode luring, GPS, biometrik dan SOS. Lengkapi eskalasi absensi 15/30/60 menit, kelelahan lintas hari, bukti sakit menyusul, pengecualian cutoff payroll saat PIC belum menjawab dan pencegahan tugas dengan SIM kedaluwarsa di semua jalur. |
| 3 · P0 Portal dan rekap | Delegasi bertanggal, masa penyelesaian, rekap buatan HR, pemeriksaan berurutan, pengembalian, revisi sebelum terkunci, PDF dan Excel | Lengkapi verifikasi hari tanpa absen, pembuatan otomatis, koreksi resmi sesudah terkunci, audit perubahan setelah ekspor dan uji akhir lintas peran. |
| 4 · P1 Administrasi | Penanda luar kota, estimasi jasa internal, pengingat kontrak, jumlah posisi kosong | Lengkapi tunjangan dan bukti pengeluaran, rekonsiliasi, pemantauan kekurangan per shift, posisi akan kosong, alur keluar karyawan dan pencabutan akses bertanggal. |
| 5 · P2 Kualitas | Permintaan jadwal, pengganti, pengaduan dan enam skor PIC, pemeriksaan supervisor dan penutupan HR | Lengkapi bukti, klarifikasi driver, pembobotan dengan pengecualian, pembinaan, analisis tren dan laporan manajemen. |

Hitungan terisi di Administrasi menunjukkan penempatan yang sudah berlaku.
Satu orang bisa tercakup dalam beberapa kontrak cabang. Jangan menjumlahkan
angka tersebut sebagai jumlah karyawan unik atau menganggapnya jumlah hadir.
Permintaan pengganti tidak menciptakan driver cadangan. Pengaduan dan skor
tidak menjatuhkan sanksi.

## Batas pengalihan per organisasi

API membaca `DRIVER_OUTSOURCING_PILOT_IDS` sebagai daftar JSON UUID organisasi penyedia.
Nilai bawaan `[]` menutup pengalihan baru di luar lingkungan development dan test.
Daftar berisi UUID membatasi pengalihan di semua lingkungan. Samakan konfigurasi
kedua server. Setelah bukti P0 ditinjau dan disetujui, pengelola rilis dapat
mendaftarkan organisasi yang disetujui. Pratinjau dan permintaan aktivasi
memeriksa batas ini. Hak Super Admin dan pemeriksaan data tetap diperlukan.

Daftar ini terpisah dari `CLIENT_PORTAL_PILOT_IDS` yang berisi UUID perusahaan
klien. Menghapus organisasi dari daftar menghentikan izin pengalihan baru.
Organisasi yang sudah beralih tetap memakai mode outsourcing. Pertahankan
riwayat dan gunakan prosedur pemulihan bila ditemukan masalah.

## Urutan aktivasi untuk pengujian

1. Siapkan salinan lingkungan terisolasi dengan akun dan identitas sintetis.
   Pastikan target database tes sebelum menjalankan fixture. Simpan cadangan
   dan uji pemulihan. Pasang migrasi 0082 untuk mode organisasi, kebijakan,
   aktivitas dan berkas, 0083 untuk delegasi, serta 0084 untuk pengajuan SIM.
   Gunakan versi backend, web dan mobile yang mendukung mode yang sama.
2. Aktifkan layanan Driver pada organisasi uji. Siapkan klien, lokasi, kontrak,
   PIC Utama, supervisor aktif dalam cakupan lokasi dan HR yang berbeda.
   Di **Kontrak & kebutuhan**, isi tanggal efektif, posisi, kelas SIM,
   supervisor, mode aktivitas, istirahat, batas jam, cutoff dan alasan.
   Pisahkan akun supervisor dari HR organisasi, auditor dan pengguna klien
   agar pemeriksaan dapat dilanjutkan.
3. Pastikan driver aktif memiliki penempatan klien yang berlaku. Periksa
   kesesuaian SIM, jadwal, kuota dan PIC secara manual. Selesaikan cadangan
   lama, order, perjalanan, izin luring serta sesi absensi yang terbuka.
   Sinkronkan perangkat dan hentikan transaksi lama selama peralihan.
4. Super Admin memeriksa daftar penghambat dan mengaktifkan satu organisasi
   uji. Periksa organisasi kontrol tetap memakai mode lama. Masuk kembali
   di perangkat dan verifikasi bahwa nomor kendaraan tidak diminta.
5. Jalankan skenario berikut. Bila ada kegagalan, hentikan perluasan aktivasi.
   Tidak ada tombol pembatalan aktivasi. Pertahankan bukti baru dan lakukan
   rekonsiliasi sebelum pemulihan dari cadangan. Downgrade ke 0081 menghapus
   data fitur baru dan hanya diuji pada database kosong.

## Skenario penerimaan

- Gunakan dua klien di alamat yang sama. Coba akses langsung melalui ID kontrak,
  dokumen dan ekspor milik klien lain. Periksa penolakan serta isi respons.
  PIC tidak boleh mendapat foto SIM, koordinat presisi, tarif atau nilai jasa.
- Gunakan 10 posisi dengan 9 driver terisi dan 1 sakit. Pastikan posisi kosong
  tetap 1. Verifikasi 8 kehadiran dari catatan aktual. Uji juga dua sesi satu
  hari, BKO, mutasi, cuti sah dan shift melewati tengah malam.
- Uji masuk 06.30, jadwal 08–17, keluar 20.15. Kandidat awal 285 menit,
  atau 255 menit bila 30 menit istirahat berada dalam interval lembur.
  Putuskan jaringan lalu kirim ulang aktivitas. Periksa urutan dan duplikasi.
- Kirim pembaruan SIM. Dokumen baru menunggu HR. Pastikan pengajuan belum
  mengubah kelayakan. Uji supervisor yang haknya dicabut dan delegasi habis.
- Buat rekap sesudah cutoff. Coba periode tumpang tindih, data belum lengkap,
  versi lama, pengembalian beralasan, revisi dan penguncian. Cocokkan PDF
  dan Excel dengan rekap terkunci. Periksa batas akhir masa penyelesaian.
  Hari belum terverifikasi harus memblokir persetujuan tanpa menetapkan alpa.

## Peta teknis

Semua rute berikut relatif terhadap `/api/v1/driver`. Server memeriksa
organisasi, peran dan sumber daya. Pembatasan tampilan hanya membantu navigasi.

| Rute | Fungsi |
| --- | --- |
| GET dan PUT `/organizations/{organization_id}/outsourcing` | Pratinjau dan aktivasi |
| PUT `/organizations/{organization_id}/outsourcing/contracts/{key}` | Tambah versi kebijakan dengan tanggal efektif dan alasan |
| POST `/activity` dan `/activity/sync` | Mulai, selesai, dinas luar kota atau lokal |
| POST `/renewal`, GET dan POST `/organizations/{organization_id}/renewals/{employee}` | Pengajuan, pemeriksaan dan keputusan SIM |
| GET `/files`, POST `/files/timesheet` dan `/files/requests` | Daftar sesuai kewenangan, rekap dan permintaan PIC |
| POST `/files/{key}/decision` | Keputusan dengan pemeriksaan versi |
| GET `/files/{key}/export?fmt=xlsx` atau `fmt=pdf` | Unduh rekap terkunci |

Lihat [kebijakan dan aktivitas](../app/driver/outsourcing.py),
[otorisasi](../app/driver/scope.py), [portal](../app/driver/portal.py),
[rekap](../app/driver/files.py) dan [tes integrasi](../tests/test_driver_outsourcing.py).

Asumsi perhitungan awal memakai pasangan tarif rupiah per jam reguler dan
lembur yang berlaku pada tanggal kerja. Tanpa tarif lengkap, estimasi tidak
ditampilkan sebagai nilai tagihan. Menit reguler mengecualikan kandidat
lembur, dan tarif lembur hanya berlaku pada menit yang disetujui. Pembulatan
ke rupiah dilakukan sekali per rekap. Contoh 540 menit kerja, 60 menit
kandidat dan 30 menit disetujui pada tarif Rp20.000 dan Rp30.000 menghasilkan
Rp175.000. Estimasi hanya untuk HR dan tidak mengubah payroll atau membuat faktur.

## Pemeriksaan ulang tiket 74

Pada uji terisolasi, aktifkan kebijakan kontrak untuk organisasi sintetis saja.
Selain durasi kerja, HR dapat memilih ambang peringatan 2–31 hari beruntun.
Kolom kosong menonaktifkan peringatan ini. Aturan dibekukan saat absen masuk.
Pergantian tanggal tengah sif tidak menambah hari. Beberapa sesi satu tanggal
kerja dihitung sekali. Peringatan tidak menutup tugas atau mengurangi upah.

Pengajuan sakit dapat masuk sebelum bukti diterima. HR organisasi atau Super
Admin selain pemohon mencatat penerimaan bukti di halaman cuti. Periksa bukti
melalui saluran resmi organisasi. Sistem mencatat waktu dan pelaku, tanpa
menyimpan berkas medis. Tindakan tersebut tidak mengubah keputusan izin.
Pengajuan sakit yang masih menunggu pada hari tanpa kehadiran menahan pembuatan
atau konfirmasi rekap terkait sampai petugas menyelesaikan pengajuan.

Jalankan migrasi sampai 0128_sick_receipt dan sinkronkan hak database sebelum
memulai worker. Draf setelah cutoff memerlukan CLIENT_DOCUMENTS_ENABLED.
Pengiriman pengingat PIC mengikuti CLIENT_PORTAL_ENABLED dan daftar pilot.
Kedua server harus menggunakan konfigurasi yang sama. Worker memerlukan INSERT
pada driver_files. API dan worker menggunakan kunci transaksi PostgreSQL yang
sama untuk mencegah draf ganda. Worker tidak memerlukan UPDATE pada kontrak.

Regresi otomatis meliputi eskalasi 15/30/60, proses berulang, hari belum
terverifikasi, SIM tidak berlaku, tinjauan cutoff, verifikasi BKO, koreksi
setelah ekspor, penggantian dokumen dan batas kontrak. Untuk menutup P0,
sertakan hasil perangkat fisik, pengiriman SOS aktual, uji perpindahan
antarserver dan persetujuan pemilik layanan. Hentikan pilot bila satu
pemeriksaan gagal. Jangan menghapus catatan atau menurunkan skema berisi data.
