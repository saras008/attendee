# Cadangan database dari dashboard

Keputusan Q1–Q18 disetujui.

## Akses dan penyimpanan

- Hanya Super Admin global (`super_admin`) dapat membuka menu dan menjalankan setiap operasi melalui API. Server memeriksa izin pada setiap permintaan.
- Cadangkan seluruh struktur dan data PostgreSQL lintas organisasi dalam format khusus pg_dump (.dump). Foto dan dokumen eksternal mengikuti prosedur terpisah.
- Simpan di ./backups/database/ pada host melalui bind mount persisten. Hapus otomatis cadangan yang lebih tua dari 14 hari.
- Sediakan Backup Sekarang dan jadwal harian pukul 02.00 WIB yang dapat diubah Super Admin.
- Dashboard menyediakan riwayat, unduh, hapus, dan pemulihan dari arsip server atau unggahan .dump yang terbukti berasal dari sistem ini.

## Pemulihan

1. Tampilkan waktu cadangan dan peringatan kehilangan perubahan seluruh organisasi setelah waktu itu. Minta konfirmasi untuk melanjutkan.
2. Minta pengguna mengetik RESTORE DATABASE dan memasukkan kembali kata sandi Super Admin. Validasi kedua tahap di server.
3. Aktifkan mode pemeliharaan dan hentikan penulisan, termasuk proses latar dan sinkronisasi absensi.
4. Buat cadangan Pre-Restore. Batalkan pemulihan jika pencadangan gagal.
5. Pulihkan ke database sementara dan verifikasi sebelum beralih. Pertahankan database lama jika gagal.

## Audit

Catat pembuatan manual dan otomatis, unduhan, penghapusan, unggahan serta pemulihan berhasil maupun gagal di luar database yang dipulihkan. Sertakan waktu, pelaksana dan alamat IP jika tersedia. Tandai proses otomatis sebagai sistem.

Lihat [ADR 0028](../../docs/adr/0028-pemulihan-database.md).

## Keamanan dan operasi

- Gunakan AES-256-GCM untuk arsip lokal dan unduhan, dengan kunci terpisah yang dapat dipulihkan operator.
- Wajibkan verifikasi ulang passkey untuk unduh, hapus dan pemulihan.
- Batalkan sesi web dan seluler setelah pemulihan. Pertahankan pencabutan akses perangkat.
- Pertahankan antrean perangkat. Rekonsiliasi izin luring dan teruskan perbedaan ke tinjauan manual.
- Periksa kapasitas sebelum membuat arsip atau memulihkan data.
- Pengaturan Sistem → Backup & Restore memuat ringkasan, jadwal, riwayat, progres dan audit.
