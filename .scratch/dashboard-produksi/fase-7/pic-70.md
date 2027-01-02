# 70 · Identitas PIC eksternal

Basis kerja lokal 86b6f0a dengan perubahan Fase 7. Uji sintetis oleh agen PIC, tanpa data pengguna nyata, pengiriman kredensial atau aktivasi. Peninjauan pemilik proses masih terbuka.

## Alur

1. Pada **Lokasi operasional**, Super Admin atau HR organisasi memilih **Akses PIC** di lokasi berkontrak. Verifikasi identitas wakil klien sebelum menyetujui. Di produksi portal dan daftar klien pilot harus dikonfigurasi agar akun dapat mengakses layanan.
2. Pilih perusahaan, lokasi, layanan dan tanggal kontrak pada satu baris. Ajukan pengguna dengan alamat baru. Selama menunggu, pengguna belum dibuat. Saat menyetujui, administrator memasukkan sandi awal yang kuat. Distribusi sandi melalui prosedur aman milik operator tetap di luar aplikasi. Jangan tulis sandi pada catatan. Tidak ada akun karyawan atau profil absensi yang dibuat.
3. PIC Utama membuka **Akses PIC** dari portal. Ia dapat mengajukan pengguna, perubahan profil atau lokasi, penggantian, pencabutan atau pelimpahan bertanggal. Untuk pindah lokasi tulis tujuan pada alasan. Administrator memeriksa tujuan dan memilih kontrak aktif milik perusahaan yang sama saat menyetujui. PIC tidak dapat menyetujui. Pengajuan langsung oleh administrator dapat diverifikasi oleh administrator yang sama.
4. Penggantian membuat identitas terpisah. Perubahan profil mempertahankan akun dan faktor kedua. Pencabutan segera menonaktifkan akun dan pelimpahannya, menaikkan versi token dan mencabut token penyegaran. Pelimpahan hanya berlaku untuk akun penerima terpisah dalam rentang tanggal lokal dan tidak dapat dilimpahkan lagi.

## Batas

[API](../../../app/client_portal/pic.py) dan [panel](../../../frontend/src/components/dashboard/portal-pic.tsx) memakai satu kontrak per akun baru. PIC Utama dapat meminta perubahan. PIC Operasional, PIC Lokasi, PIC Finance, PIC Auditor dan Viewer memperoleh akses baca sesuai kontrak. Penamaan profil tidak memberikan otomatis izin keuangan, unduhan, persetujuan atau hak PIC Utama Driver. Profil khusus Driver tetap melalui proses terpisah. Tidak ada konversi massal akun lama. Jalur autentikasi, MFA, perangkat dan verifikasi sesi mengikuti mekanisme web yang sudah ada.

[Pemeriksaan cakupan](../../../app/permissions/dependencies.py) memeriksa kembali masa akses dan sumber pelimpahan di server. [Portal](../../../app/client_portal/service.py), [pengaduan](../../../app/phase6/service_complaints.py) serta [Driver](../../../app/driver/report_access.py) memfilter kontrak. Apabila roster tidak dapat membedakan dua kontrak aktif pada lokasi dan layanan yang sama, agregat ditolak. Masa penyelesaian tetap memerlukan persyaratan [72](akhir-72.md).

## Bukti dan pemulihan

- [Skenario API](../../../tests/test_pic_access.py) menguji pendaftaran tanpa karyawan, peran administrator organisasi lain, lokasi B dan layanan lain di lokasi A, mutasi dengan versi token lama, akses ekspor, pelimpahan, kedaluwarsa dan pencabutan. Lima tes PostGIS 16 lulus melalui scripts/test-isolated.sh termasuk portal dua zona, pengaduan dan siklus Driver.
- [Uji antarmuka](../../../frontend/src/components/dashboard/portal-pic.test.tsx) memeriksa permintaan tanpa kredensial dan pilihan kontrak saat persetujuan. Sembilan uji web termasuk halaman lokasi dan agregat lulus. TypeScript, ESLint terkait dan Ruff berkas baru lulus. Uji perangkat autentikasi fisik dan penerimaan klien belum dilakukan.
- Terapkan [migrasi 0126](../../../migrations/versions/0126_pic.py) dan hak API sebelum menerbitkan versi ini. Jika ditemukan masalah, segera cabut akun yang terdampak, tahan aktivasi portal, pertahankan jurnal lalu pulihkan versi yang memahami pembatasan kontrak. Jangan kembali ke versi lama yang hanya membaca relasi perusahaan. Downgrade menolak menghapus tabel berisi riwayat.

Putaran berikutnya lulus tujuh pengujian API, termasuk uji PIC dengan larangan pelimpahan berantai, test_client_portal serta test_release_features. Uji PIC tumpang tindih dengan kelompok sebelumnya.
