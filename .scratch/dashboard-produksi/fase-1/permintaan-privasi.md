# 12 · Register privasi

31 Desember 2026 · 0bab090 dengan perubahan lokal · Codex · [Tiket](../issues/12-requests.md) · [Pembersihan](pembersihan.md)

Sebelumnya antrean HR hanya mencatat permintaan foto lokal. [Register web](<../../../frontend/src/components/settings/privacy-register.tsx>) tersedia di Pengaturan → Watermark & Bukti Foto untuk petugas yang ditunjuk. Daftar PRIVACY_OFFICERS berupa larik UUID dan kosong secara bawaan. [Server](../../../app/api/v1/endpoints/privacy.py) membatasi pada sesi web, akun Super Admin atau HR organisasi tanpa pembatasan kantor, dan organisasi asal akun. Penulisan memerlukan MFA dalam lima menit. Auditor, pengguna klien dan HR lokasi tidak memperoleh akses. Tabel baru hanya dipakai oleh layanan aplikasi. Pembatasan organisasi dilakukan dalam kueri API dan kunci asing gabungan, tanpa kebijakan RLS baru.

Masukkan nomor karyawan serta kode berkas unik per organisasi. Simpan tujuan, dasar, alasan, kategori, rincian insiden dan dokumen pendukung dalam berkas resmi terpisah. Persetujuan dapat dicabut. Akses, koreksi, penghapusan dan insiden dapat ditutup atau ditolak. Pencatatan tidak mengubah data sumber atau mengirim laporan keluar. Penahanan mencakup bukti karyawan pada pekerjaan yang tercantum di tiket 11. Petugas lain mengonfirmasi, menolak atau melepasnya. Tanggal tinjauan tidak mengakhiri perlindungan. Penghapusan baru dan yang masih terbuka masuk pemeriksaan, tetap memerlukan keputusan manual setelah pelepasan. HR tidak dapat menandai permintaan foto lokal selesai selama penahanan.

## Bukti dan pemulihan

[Uji backend](../../../tests/test_privacy_cases.py) memisahkan pengujian sesi web dengan autentikator sintetis dari pengujian alur beberapa petugas yang mengganti dependensi sesi web. Cakupan meliputi penolakan lintas organisasi, versi lama, persetujuan sendiri, MFA kedaluwarsa dan audit. [Uji UI](../../../frontend/src/components/settings/privacy-register.test.tsx) mencakup verifikasi yang dibatalkan dan pengiriman formulir. Dari frontend jalankan npm run typecheck dan npm test. ESLint terfokus pada halaman Pengaturan, register, uji dan antrean foto.

[Migrasi 0097](../../../migrations/versions/0097_privacy_cases.py) lulus naik, turun ke 0096, naik kembali dan bootstrap pada PostGIS kosong sekali pakai. Untuk menonaktifkan, kosongkan daftar petugas dan jeda pekerjaan terkait. Jangan turunkan skema berisi perkara aktif karena tabel akan terhapus. Verifikasi daftar petugas, berkas resmi, prosedur insiden, masa simpan register dan pemulihan lengkap bersama pemilik kebijakan sebelum aktivasi. UAT belum dilakukan.

Hasil akhir lokal — 210 uji frontend, TypeScript, ESLint terfokus dan tiga uji privasi backend lulus. Hasil rangkaian backend tercantum pada tiket 11.
