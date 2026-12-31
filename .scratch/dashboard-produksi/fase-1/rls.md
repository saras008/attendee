# Tiket 04 · Isolasi PostgreSQL untuk direktori lokasi

31 Desember 2026 · Salinan kerja 0bab090 dengan perubahan lokal. [Tiket](../issues/04-rls.md) · [Migrasi](../../../migrations/versions/0092_office_reader.py) · [Worker](../../../app/security/office_reader.py) · [Regresi](../../../tests/test_rls.py)

Kebijakan 0025 sudah mencakup pelaporan. Dua uji awal menggunakan koneksi pemilik dengan pergantian peran. Pilot 0092 menambahkan pembaca khusus pada public.offices. Akun aplikasi utama tetap harus memeriksa semua lingkup.

## Batas kepercayaan

Berikan peran attendance_office_reader hanya ke login worker terpisah tanpa hak pemilik, superuser, BYPASSRLS, pewarisan atau keanggotaan peran pelaporan. Periksa hak efektif sebelum koneksi dibuka. Worker mengambil identitas dari pekerjaan terautentikasi. Parameter PostgreSQL dapat diubah oleh pemegang koneksi sehingga tidak boleh menerima SQL langsung dari pengguna. SET LOCAL dan set_config lokal transaksi membatasi konteks sampai commit atau rollback.

Pembaca hanya mendapat id, organization_id, name dan code. HR dengan hak organisasi penuh dapat membaca lokasi aktif dalam cakupannya. Admin lokasi hanya dapat membaca lokasi yang ditugaskan. Kebijakan memeriksa akun, organisasi, penghapusan lokasi dan pemberian peran setiap pernyataan. Fungsi pemeriksa memiliki search_path tetap dan tidak dapat dipanggil publik.

## Verifikasi dan pemulihan

Jalankan `scripts/test-isolated.sh tests/test_rls.py` hanya pada PostGIS sementara yang dibuat skrip. Uji memakai login nonpemilik dan satu koneksi fisik, berganti organisasi A dan B, menguji penolakan baca akun dan tulis lokasi, konteks kosong, pencabutan HR serta akses admin lokasi yang tetap sah.

Pada simulasi staging lokal dengan konfigurasi produksi sintetis, upgrade ke 0093, downgrade ke 0091, upgrade ulang dan bootstrap berhasil. Untuk pemulihan hentikan worker, cabut keanggotaan login dan turunkan migrasi berurutan. Peran NOLOGIN lintas database tetap ada. Pertahankan kebijakan 0025. Peninjauan DBA atas hak aktual dan uji staging bersama masih terbuka. Tidak ada pemberian hak ke akun produksi. Perluasan mengikuti [05](../issues/05-rlswave.md).

Tiga uji PostgreSQL lulus dalam [rangkaian 33 uji backend](sesi.md). Dua lokasi di tiap organisasi membedakan izin seluruh organisasi dari izin satu lokasi. Lokasi nonaktif tidak muncul. Identitas koneksi tetap sama setelah kesalahan izin dan rollback. Tidak ada perubahan UI pada tiket ini. Verifikasi otomatis oleh Codex.
