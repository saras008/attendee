# Template shift per lokasi operasional

Keputusan diterima. ADR ini menggantikan aturan kepemilikan dan keunikan kode pada [ADR 0018](0018-template-shift-dan-penguncian-referensi.md). Lihat [panduan migrasi](../shift-site-migration.md) sebelum aktivasi. Aturan lain tetap berlaku kecuali jika diubah di bawah ini.

Setiap template shift dimiliki tepat satu lokasi operasional dan kodenya unik dalam lokasi tersebut. Dua lokasi dalam organisasi yang sama dapat memakai kode PAGI dengan jam berbeda dan mengelolanya secara mandiri.

Aturan ini berlaku untuk seluruh organisasi dan layanan, termasuk Security dan Cleaning. Organisasi tidak dapat memilih kembali katalog bersama.

## Akses dan penggunaan

Server membatasi akses berdasarkan organisasi, lokasi yang diizinkan, dan peran. Hanya `super_admin` dan `hr_admin` yang dapat mengelola template. Hak baca per peran tetap mengikuti ADR 0018.

Server menolak penggunaan template dari lokasi lain di semua modul, termasuk jadwal mingguan, matriks, rotasi, roster, penugasan langsung, BKO, patroli, cleaning, dan target staffing. BKO memakai template lokasi tujuan.

## Penguncian dan audit

Lokasi pemilik selalu terkunci sejak pembuatan. Selama belum ada referensi operasional, admin dapat mengubah kode, jam kerja, penanda melewati tengah malam, durasi istirahat, dan toleransi. Begitu ada referensi, termasuk draf, hanya nama dan status yang dapat diubah. Perubahan jam kerja memerlukan template baru. Status aktif dan nonaktif dapat saling beralih. Keduanya dapat diarsipkan secara permanen.

Catat seluruh tindakan pengelolaan template dalam log audit, termasuk penyalinan massal dan penyelesaian migrasi manual. Catat pelaku, waktu, organisasi, lokasi yang terkait termasuk sumber dan tujuan jika relevan, perubahan, serta hasil operasi.

## Penugasan dan publikasi

Untuk penugasan langsung, admin memilih lokasi sebelum memilih template. Pilihan terbatas pada penempatan karyawan yang sah dan dapat diakses admin. Sistem otomatis memilih satu-satunya lokasi yang memenuhi syarat dan menyimpan lokasi bersama penugasan.

BKO pengganti mengikuti lokasi, pos, tanggal, jam, dan template penugasan yang digantikan. Sistem mengisi dan mengunci template tersebut, termasuk jika template sudah nonaktif atau diarsipkan setelah jadwal terbit. BKO tambahan memerlukan template aktif lokasi tujuan.

Saat template menjadi nonaktif atau diarsipkan, riwayat absensi tetap tersimpan dan jadwal terbit tetap berlaku. Server menolak pemakaian template tersebut untuk penugasan baru di luar pengecualian BKO pengganti. Pengguna wajib memilih template aktif saat menyalin jadwal yang memakai template tersebut atau sebelum menerbitkan draf yang masih merujuknya.

Penugasan langsung dan rotasi yang sudah disahkan tetap berjalan sampai tanggal akhir yang disepakati meskipun template kemudian dinonaktifkan atau diarsipkan. Perpanjangan, perubahan yang menghasilkan penugasan baru, dan rotasi baru memerlukan template aktif.

Jika tidak ada template aktif, sistem memblokir pembuatan jadwal yang memerlukan shift. Pengisian OFF atau libur tetap diperbolehkan. Tampilkan “Lokasi ini belum memiliki template shift aktif.” Pengguna yang berwenang mendapat tombol menuju pengelolaan template.

## Migrasi dan riwayat

Migrasi membuat satu salinan independen per pasangan template lama dan lokasi yang terbukti pernah menggunakannya. Setiap salinan mempertahankan seluruh konfigurasi dan status asal, termasuk nonaktif atau arsip. Migrasi menghubungkan kembali setiap referensi operasional yang lokasinya diketahui ke salinan lokasi tersebut tanpa mengubah riwayat. Template yang belum pernah digunakan masuk daftar peninjauan admin.

Jika lokasi suatu catatan historis tidak dapat dipastikan, catatan itu tetap merujuk template lama yang terkunci. Template tersebut tidak tersedia untuk penugasan baru. Penempatan karyawan saat ini tidak cukup untuk menentukan lokasi penugasan terdahulu.

Jika lokasi penugasan yang masih berlaku belum pasti, admin wajib menyelesaikan pemetaan melalui daftar peninjauan sebelum sistem baru diaktifkan. Sistem tidak boleh menebak lokasi atau menghentikan penugasan secara otomatis.

## Halaman Template Shift

Pengguna memilih organisasi lalu lokasi operasional. Jika hanya satu lokasi yang dapat diakses, sistem memilihnya otomatis. Jika ada beberapa lokasi, pengguna dapat mencari lokasi atau memilih **Semua Lokasi** untuk melihat daftar dengan kolom lokasi dalam organisasi terpilih.

Pembuatan template selalu memerlukan satu lokasi pemilik. Lokasi terkunci sejak template dibuat. Untuk memperbaiki kesalahan lokasi, admin dapat menyalin template aktif ke lokasi yang benar lalu mengarsipkan template asal.

## Penyalinan oleh admin

Admin dapat menyalin satu atau beberapa template aktif dari satu lokasi ke satu atau beberapa lokasi lain dalam organisasi yang sama, sesuai hak akses. Setiap salinan berdiri sendiri dan langsung aktif. Template nonaktif dan arsip tidak dapat disalin antar lokasi.

Penyalinan mempertahankan angka jam lokal. Shift 07.00–15.00 WIB di Jakarta menjadi 07.00–15.00 WITA di Makassar.

Sebelum konfirmasi, pratinjau menampilkan jumlah salinan yang akan dibuat dan konflik kode per lokasi tujuan. Sistem melewati pasangan template dan lokasi yang mengalami konflik kode, lalu memproses pasangan lainnya. Ringkasan hasil mencantumkan salinan yang berhasil dan yang dilewati beserta alasannya.

Saat menyalin jadwal minggu sebelumnya untuk karyawan yang berpindah lokasi, sistem memperingatkan pengguna dan meminta pengguna memilih ulang template di lokasi tujuan, meskipun kodenya sama.

Lokasi baru dimulai tanpa template. Admin dapat memilih **Buat Template** atau **Salin dari Lokasi Lain**.

## Alternatif

Katalog bersama untuk seluruh organisasi seperti pada ADR 0018 memudahkan penggunaan ulang tetapi mengharuskan setiap lokasi memakai definisi yang sama untuk satu kode. Berbagi satu template di beberapa lokasi pilihan juga membuat perubahan pada satu template berdampak ke beberapa lokasi.
