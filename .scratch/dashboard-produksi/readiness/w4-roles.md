# Gelombang 4 · Identitas layanan PostgreSQL

31 Desember 2026 UTC · basis 0bab090 dengan perubahan lokal. Semua pemeriksaan memakai konfigurasi sintetis atau kontainer baru, tanpa koneksi ke database pengguna. Peninjauan DBA dan pengujian staging dengan volume representatif masih diperlukan.

## Urutan dan batas kewenangan

Gunakan [provisioner](../../../app/security/database_roles.py) melalui pekerjaan Compose satu kali. Tahap `prepare` memerlukan URL administrator dan enam kata sandi berbeda, masing-masing 32–128 karakter dari huruf ASCII, angka, garis bawah atau tanda hubung. Rahasia baru harus berasal dari pengelola rahasia. Nama variabel mengikuti pola `ATTENDANCE_API_PASSWORD` sampai `ATTENDANCE_REPLICA_PASSWORD`. Jangan menempatkan kredensial administrator dalam proses API, monitor atau worker antrean. Untuk volume lama, cadangkan terlebih dahulu dan hentikan penulis selama jendela pemeliharaan. Provisioner mengatur ulang kata sandi login yang dikelola sesuai konfigurasi.

1. Administrator menjalankan `python -m app.security.database_roles prepare`. Tahap ini memeriksa kepemilikan, menyiapkan ekstensi dan peran pembaca, serta memindahkan kepemilikan tabel aplikasi yang dikenal ke migrator. Login asing dengan nama sama dan keanggotaan role yang tidak diharapkan menghentikan pekerjaan. Gunakan database khusus aplikasi. Tinjau tabel tambahan dengan DBA sebelum migrasi.
2. Login `attendance_migration` menjalankan Alembic dan bootstrap. Migrator memiliki hak DDL pada skema publik dan tabel sementara yang dibutuhkan migrasi 0071. Migrator tidak membutuhkan CREATEROLE, CREATEDB atau BYPASSRLS. Migrasi historis 0025 dan 0027 menggunakan pembaca yang telah disiapkan. Untuk volume pra-0094 verifikasi ACL awal serta hak bawaan pemilik sebelum melanjutkan.
3. Administrator menjalankan `python -m app.security.database_roles grant`. Tahap ini mencocokkan inventaris 128 tabel dan revisi Alembic, kemudian menerapkan hak akses. Perubahan skema berikutnya membutuhkan tinjauan daftar tabel. Langkah ini juga diterapkan pada kandidat restore setelah rekonsiliasi karena restore menggunakan `--no-owner --no-acl`.
4. Verifikasi identitas layanan, pembacaan status replika, otorisasi negatif lintas organisasi serta login sesudah pemulihan. Bila salah satu tahap gagal, jangan alihkan trafik. Pertahankan sumber aktif beserta cadangan dan tinjau status ACL, bukan memberi hak superuser ke layanan.

| Login | Lingkup |
|---|---|
| attendance_api | DML operasional, katalog role hanya baca, tiga tabel audit hanya baca dan tambah. Tidak dapat mengambil peran migrator atau pembaca pilot. |
| attendance_worker | Pembacaan untuk laporan, notifikasi, foto, penempatan dan retensi. Penulisan terbatas pada daftar eksplisit. Tidak dapat mengubah akun atau hak akses. |
| attendance_monitor | Hanya SELECT profil penyimpanan dan antrean pemberitahuan untuk pemeriksaan kesehatan. |
| attendance_backup | Hanya baca seluruh tabel aplikasi, revisi dan konfigurasi ekstensi PostGIS untuk pg_dump dan pembanding pemulihan. Lindungi sebagai akses lintas organisasi. |
| attendance_replica | Replikasi fisik. Batasi koneksi ke host standby dengan TLS dan aturan jaringan. Pisahkan dari pengguna SQL biasa. |

Semua login layanan adalah non-superuser tanpa pewarisan keanggotaan dan tidak memiliki BYPASSRLS. Fungsi pemeriksaan replika hanya mengembalikan boolean. Identitas API dan worker tetap memiliki akses operasional lintas organisasi pada tabel yang diperlukan. Kebijakan SQL per layanan menjaga pembaca khusus tetap terpisah. Isolasi tenant bagi pengguna akhir tetap bergantung pada validasi server. Jangan membagikan login layanan kepada pengguna atau pelapor. Kebijakan organisasi untuk klarifikasi tetap berlaku bagi API. Pekerjaan persiapan mengubah hak cluster sehingga harus dijalankan pada instalasi khusus dan ditinjau terlebih dahulu.

## Bukti uji

- `python -m scripts.database_roles_drill` lulus pada image lokal PostGIS 16-3.4. Peluncur membuat kontainer tmpfs pada port acak loopback, memeriksa penanda database `attendance_test`, dan menghapus kontainer setelah selesai. Uji migrasi, bootstrap dan pengulangan prepare/grant berhasil melalui 0116. Uji penolakan DDL, TRUNCATE, pengambilalihan peran, mutasi katalog revisi, akses monitor ke akun, mutasi akun oleh worker dan mutasi oleh pencadang berhasil. Dump nyata dengan pembaca khusus berhasil dipulihkan di database berbeda. Sesudah pemberian hak ulang, pembacaan API cocok dan DDL tetap ditolak.
- Percobaan awal pada PostGIS 16-3.5 menemukan kebutuhan TEMP untuk migrasi 0071 dan pembacaan konfigurasi ekstensi Tiger saat dump. Perbaikannya hanya memberi TEMP kepada migrator dan hak baca konfigurasi ekstensi yang terdaftar kepada pencadang. Koordinator mengulangi latihan pada 16-3.5 hingga lolos.
- `python -m pytest --noconftest -q tests/test_cutover.py tests/test_production_process.py` meluluskan 48 uji dalam 10,51 detik. Uji konfigurasi produksi terpisah dari migrasi sintetis dengan APP_ENV=test. Beberapa uji juga dicatat di jalur API. Pemeriksaan Ruff terfokus lulus.

Belum ada bukti pemindahan kepemilikan pada seluruh variasi volume lama, uji setiap endpoint dan pekerjaan di bawah akun baru, atau pengalihan produksi. Terapkan pengujian per peran dan putar kredensial secara terkoordinasi sebelum aktivasi.
