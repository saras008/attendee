# Tambahkan isolasi baris PostgreSQL secara bertahap

Backend tetap memeriksa organisasi, lokasi, kontrak dan tindakan pengguna, sementara Row-Level Security (RLS) menambah perlindungan saat suatu kueri melewatkan batas organisasi. Penerapan serentak berisiko mengganggu pekerjaan lintas organisasi yang sah, sehingga setiap tahap memerlukan migrasi dan pengujian akun aplikasi nonpemilik tabel, pemberian beberapa peran, administrasi, inisialisasi, migrasi dan worker. Keputusan ini menetapkan rancangan dan belum menyatakan RLS aktif.
