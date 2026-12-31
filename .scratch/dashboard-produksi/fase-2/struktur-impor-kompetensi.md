# Struktur organisasi, impor dan kelayakan tugas

31 Desember 2026 · Salinan kerja berbasis 0bab090 · Verifikasi lokal Codex dengan PostGIS sementara dan data sintetis · [Urutan Fase 2](persiapan.md)

## 18 · Struktur dan pengawasan

[Wilayah](../../../app/site_clients/service.py) tetap opsional pada lokasi. HR mengelola divisi dan jabatan melalui direktori yang ada. Mengganti jabatan, wilayah atau atasan tidak membuat pemberian peran. Profil menyimpan atasan tetap. [Pemeriksaan server](../../../app/services/employee_service.py) mencocokkan organisasi, status profil, akun aktif, peran pengawas dan lingkup lokasi. Sebelumnya pemeriksaan hanya menolak diri sendiri. Penelusuran rantai sekarang menolak siklus langsung maupun tidak langsung. Kunci transaksi per organisasi mencegah dua perubahan bersamaan saling melewatkan.

Di Karyawan → Penugasan → Atasan pengganti sementara, HR memilih seorang pengawas yang sudah berwenang dan periode tanggal lokal. Tanggal terakhir termasuk. Penggantian yang dimulai hari ini berlaku sejak disimpan. HR dapat mengakhirinya lebih awal. Karyawan dan pengganti tidak dapat menunjuk diri sendiri. Satu profil hanya dapat memiliki satu penggantian aktif atau terjadwal. Pemeriksaan siklus mempertimbangkan juga hubungan mendatang secara konservatif. Jika terjadi konflik, akhiri atau tunggu periode berjalan sebelum menetapkan hubungan baru.

[Model](../../../app/models/entities.py) menentukan pengawas saat pembacaan profil operasional dan saat menyaring daftar. Hak meninjau berdasarkan hubungan atasan kembali kepada atasan tetap setelah periode berakhir. Akses yang berasal dari peran lain tetap mengikuti lingkup peran tersebut. Penggantian struktur ini tidak memindahkan peran atau memberikan pelimpahan tindakan [24](../issues/24-delegate.md). [Uji struktur](../../../tests/test_structure.py) mencakup promosi, perubahan gabungan yang ditolak tanpa perubahan sebagian, siklus dua dan tiga orang, periode Maret–April, pembatalan, dan perpindahan akses dengan sesi yang sama.

## 21 · Impor dan pemulihan

Di Karyawan → Impor, unduh [template Excel](../../../app/services/employee_workbook.py) atau CSV. Gunakan satu lembar XLSX tanpa formula atau CSV UTF-8. Pilih organisasi dan validasi. [Dialog](../../../frontend/src/components/employees/employee-import-dialog.tsx) menampilkan seluruh baris. Pada nomor induk yang sudah ada, HR dapat melihat perbedaan nama, layanan, tanggal masuk, divisi dan jabatan. Impor hanya membuat profil baru. Perubahan profil lama harus dilakukan secara eksplisit di detail karyawan. Akun dan peran tidak dibuat oleh impor.

Secara bawaan, satu kesalahan membatalkan penyimpanan seluruh berkas. Untuk menyimpan baris valid, centang pilihan parsial sebelum konfirmasi. [Layanan](../../../app/services/employee_import_service.py) memeriksa ulang berkas, mengisolasi kesalahan integritas per baris dan mencatat hasil agregat. Unduh CSV baris gagal sebelum menutup dialog. CSV ini mengandung data pribadi. Periksa nilai berawalan tanda petik pelindung rumus dan cocokkan kolom tambahan dengan berkas asli. Perbaiki, validasi ulang dan impor berkas pemulihan. Simpan secara terbatas dan hapus sesuai kebijakan organisasi.

[Uji impor](../../../tests/test_imports.py) mencakup kegagalan penyimpanan sintetis, transaksi atomik, pemulihan baris April tanpa mengubah profil Maret, konflik dan penolakan rumus. Batas bawaan tetap 1.000 baris per unggahan. Pengujian beban 5.000 baris dan antrean skala penuh belum dilakukan.

## 23 · Kompetensi dan masa berlaku

Di Karyawan → Penugasan → [Kompetensi dan masa berlaku](../../../frontend/src/components/employees/qualification-panel.tsx), HR mencatat kode bukti, tanggal mulai dan tanggal akhir bila ada. Gunakan kode yang konsisten, misalnya KTA, KONTRAK atau P3K. Periode kode yang sama tidak boleh tumpang tindih. Cabut bukti keliru dan catat ulang. SIM dibaca dari Administrasi Driver, tanpa membaca berkas atau nomor SIM.

Aturan berlaku bagi seluruh layanan dalam organisasi, satu lokasi atau satu pos. Wajib berarti bukti harus berlaku saat tugas dimulai. Tambahan tidak menghapus kewajiban lain. Persyaratan kontrak Driver tetap berlaku. Untuk mengganti aturan, tinjau dampak pencabutan sebelum menghapus dan membuat ulang. Pengingat dalam dashboard menggunakan ambang 90, 60, 30, 14 dan 7 hari yang dapat diubah per aturan. Bila kode sama muncul di beberapa aturan satu layanan, panel menggabungkan ambang. Daftar pengingat layanan menampilkan masa berlaku terbaru yang sudah dimulai. Tidak ada pengiriman eksternal baru.

[Pemeriksaan](../../../app/services/qualifications.py) diterapkan di roster, BKO, tugas pos keamanan, penugasan shift kebersihan, alokasi order dan awal perjalanan Driver. Penugasan lama tidak dibatalkan otomatis. [Uji kelayakan](../../../tests/test_qualifications.py) membuktikan SIM berlaku sampai 31 Maret, ditolak 1 April untuk pos wajib dan tetap opsional di pos lain. Uji juga mencakup penolakan klien, organisasi berbeda, periode tumpang tindih, pengingat dan pencabutan. Kelayakan ini tidak menerbitkan jadwal otomatis.

## Migrasi dan pemulihan

[Migrasi 0101](../../../migrations/versions/0101_qualifications.py) menyimpan bukti dan aturan. Indeks unik menggunakan NULLS NOT DISTINCT sehingga membutuhkan PostgreSQL 15 atau lebih baru. [Migrasi 0102](../../../migrations/versions/0102_acting_manager.py) menambah hubungan pengganti tanpa mengubah atasan tetap. Upgrade ke 0102, downgrade ke 0100, upgrade ulang dan bootstrap lulus pada PostGIS sintetis. Sebelum rollback, hentikan penetapan aturan, penggantian atasan dan penugasan baru. Rekonsiliasi jadwal dan akses serta amankan bukti, aturan dan periode pengganti. Downgrade menghapus informasi tersebut. Pengembalian skema tidak membatalkan profil yang telah diimpor.

Pilot dan produksi ditahan. Periksa lingkup database, zona waktu, konfigurasi pengingat, kode kompetensi serta alur pengawasan bersama HR di staging sebelum aktivasi.

## Hasil uji lokal

Empat putaran terfokus menghasilkan 20, 16, 22 dan 4 uji lulus. Setelah mengeluarkan kasus berulang, ada 53 pengujian backend berbeda. Peringatan deprekasi pytest-asyncio masih muncul. Pengujian gabungan menemukan penyimpanan status penghentian yang terlalu dini. Setelah urutan diperbaiki, pencabutan perangkat dan serah terima lulus lagi. Dua pengujian pemulihan perangkat menggunakan data contoh tanpa penanda verifikasi identitas. Data contoh kini sesuai dengan syarat persetujuan yang berlaku.

Seluruh 227 pengujian frontend lulus, termasuk [tanggal pengganti](../../../frontend/src/components/employees/employment-review.test.tsx), [impor parsial dan Excel](../../../frontend/src/components/employees/employee-import-dialog.test.tsx) dan [kelayakan pos](../../../frontend/src/components/employees/qualification-panel.test.tsx). Pemeriksaan tipe, lint komponen terkait dan pemeriksaan spasi Git lulus.

Untuk mengulang pemeriksaan utama pada database sementara, jalankan perintah berikut dari akar proyek.

```sh
scripts/test-isolated.sh tests/test_structure.py tests/test_imports.py tests/test_qualifications.py tests/test_employment.py tests/test_tenant_isolation.py
cd frontend
npm run typecheck
npm test
```
