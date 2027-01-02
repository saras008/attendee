# Rancangan portal Kebersihan

Portal Kebersihan mengelompokkan pekerjaan dalam tiga tab sesuai hak akses pengguna.

## Navigasi

| Tab | Tujuan |
| --- | --- |
| Area | Mengelola area dan checklist |
| Penugasan | Menentukan siapa yang membersihkan setiap area dan kapan |
| Monitoring | Memantau progres, hasil pekerjaan, dan inspeksi |

- **Area** menampilkan tombol **Tambah Area**, **Template Area**, dan **Standar & Versi** di atas daftar area.
- **Penugasan** menggabungkan **Shift Ini** dan **Penugasan Area** dalam satu tampilan. **Pola Mingguan** tampil bersama tindakan penugasan lainnya. Pengelola tanpa akses ke jadwal terbit tetap dapat menautkan area ke roster yang tersedia.
- **Monitoring** menampilkan **Ringkasan HR** langsung bersama progres dan hasil inspeksi bagi pengguna yang berwenang.

## Tambah Area

Pilih lokasi, isi nama area, lalu buat checklist atau salin dari area lain tanpa harus membuat template. Ketiganya wajib. Kode area dibuat otomatis.

Lantai dan catatan bersifat opsional. Contohnya, lobi bisa langsung berada di bawah lokasi, sedangkan pantry bisa dikelompokkan di Lantai 2.

Bagian **Pengaturan tambahan** tertutup saat formulir dibuka. Bagian ini memuat prioritas, jumlah minimum petugas, dan kewajiban inspeksi.

## Penugasan

Supervisor memilih tanggal, lokasi, dan shift. Sistem menampilkan petugas dari jadwal yang sudah diterbitkan dan menggunakan jam kerja mereka. Satu petugas dapat menangani beberapa area. Beberapa petugas di satu area berbagi checklist dan progres dalam penugasan yang sama.

Gunakan **Tugaskan** pada baris area untuk membuat penugasan. Pilih petugas utama dan centang petugas lain jika mereka bekerja bersama. Untuk menambahkan rekan kerja setelah pekerjaan dimulai, pilih **Ubah tugas** atau **Kelola petugas**. Progres tetap tersimpan.

Gunakan **Salin dari kemarin** atau **Salin dari minggu lalu** untuk meninjau penugasan sebelum menyalin. Sistem melewati area yang sudah ditugaskan pada shift tujuan. Gunakan **Pola Mingguan** untuk jadwal berulang.

## Monitoring

| Status | Arti |
| --- | --- |
| Belum ditugaskan | Belum ada petugas |
| Belum dikerjakan | Petugas sudah ditentukan dan belum memulai pekerjaan |
| Sedang dikerjakan | Sebagian langkah sudah selesai |
| Menunggu inspeksi | Langkah wajib selesai dan hasil perlu diperiksa |
| Selesai | Semua persyaratan terpenuhi |

**Terlambat** dan **Perlu perbaikan** merupakan penanda tambahan. Inspeksi mengikuti pengaturan area dan kebijakan HR yang berlaku. Jika inspeksi tidak diperlukan, pekerjaan otomatis selesai saat semua persyaratan terpenuhi. Jika pemeriksa meminta perbaikan, petugas hanya mengulang langkah yang bermasalah.

## Tampilan Area

Pilih lokasi, cari nama area, atau filter berdasarkan lantai. Tabel berisi nama area, lantai, jumlah tugas checklist, status, dan aksi. Statistik pekerjaan tersedia di Monitoring.

Klik nama area untuk membuka panel kanan berisi lokasi, lantai, checklist, catatan, dan tombol **Edit Area**. Formulir memungkinkan pengguna memilih lantai yang ada atau mengetik lantai baru. Pengguna dapat mengurutkan tugas dan menandai tugas tertentu sebagai opsional. Tugas baru wajib secara default.

Menu aksi berisi **Edit Area**, **Duplikat Area**, dan **Nonaktifkan Area**. Area nonaktif dapat diaktifkan kembali. Riwayat pekerjaan tetap tersimpan.

## Aturan perubahan area

- Nama area harus unik pada lokasi dan lantai yang sama. Misalnya, Toilet boleh ada di lantai 1 dan lantai 2 dalam satu gedung.
- Saat menduplikasi area, pengguna cukup menyesuaikan nama atau lantai. Checklist, catatan, dan pengaturan ikut disalin. Riwayat dan penugasan tetap di area asal.
- Perubahan checklist hanya berlaku untuk penugasan baru. Penugasan yang sudah dibuat tetap memakai checklist sebelumnya.
- Jika masih ada pekerjaan aktif, cegah penonaktifan dan tampilkan pesan “Area ini masih memiliki pekerjaan aktif. Selesaikan atau batalkan penugasan terlebih dahulu.”

## Pelaksanaan berulang dan inspeksi

Setelah migrasi 0121 dan pembaruan izin basis data, pilih lokasi dengan kontrak Cleaning aktif. Di penugasan, bagi rentang waktu yang belum memiliki bukti menjadi 2–48 pelaksanaan dengan interval menit. Pelaksanaan terakhir berakhir pada batas jadwal asli. Tim dan daftar langkah disalin, progres dan inspeksi terpisah. Untuk pengulangan antarhari gunakan pola roster mingguan.

Sebelum kegiatan dimulai, atur bobot setiap langkah hingga total 100, batas lulus dan langkah kritis. Saat menginspeksi, tandai setiap langkah gagal. Server menghitung nilai dan mewajibkan pekerjaan ulang bila ada kegagalan kritis atau nilai di bawah batas.

Di Area, buka **Bahan dan peralatan** untuk mencatat pemakaian, permintaan, isi ulang dan kondisi alat. Peringatan muncul saat saldo mencapai atau melewati batas minimum ke bawah. Permintaan tidak menambah stok hingga isi ulang dicatat.

## QR area

Selesaikan uji perangkat sebelum aktivasi. Unduh label saat diterbitkan dan batasi akses ke berkas tersebut. Rotasi membatalkan label lama, termasuk kiriman luring yang belum pernah diterima. Pastikan antrean perangkat tersinkron sebelum mengganti QR. Perbarui daftar tugas setelah perubahan.

Petugas memindai label saat mengirim checklist. Jika label rusak, isi alasan dan kirim foto sebelum serta sesudah dari akun dan pelaksanaan yang sama. Permintaan ini perlu inspeksi. QR statis bisa disalin sehingga tidak membuktikan keberadaan fisik. Progres Cleaning tidak mengubah absensi.
