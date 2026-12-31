# Backup Foto dari R2

Di **Laporan & tata kelola → Backup Foto**, pilih organisasi, klien, satu atau semua lokasi yang diizinkan, rentang 1–7 hari dan satu atau beberapa kategori. Pilihan awal adalah kemarin menurut kalender perangkat. Hari ini dapat berubah selama pemrosesan. Tekan **Periksa Data**, tinjau jumlah dan estimasi, lalu konfirmasikan persetujuan penggunaan data sebelum memilih **Buat Backup**.

## Aktivasi

1. Terapkan migrasi dengan `alembic upgrade head` dalam proses rilis. Migrasi `0091_photo_backups` membuat tabel antrean dan riwayat.
2. Siapkan profil R2 privat aktif pada API dan worker, termasuk akses HeadBucket, baca sumber, tulis, baca dan hapus hasil di prefiks `backups/`. Pertahankan akses ke profil lama selama bukti dan ZIP masih berlaku. Jika memakai pengaturan dari lingkungan, pertahankan bucket yang sama untuk profil tanpa ID. Jangan publikasikan bucket.
3. Tetapkan `BACKUP_USERS` sebagai larik JSON berisi UUID akun yang disetujui pada API dan worker. Nilai awal `[]` menutup akses. Hanya Super Admin atau HR Admin dengan izin ini yang dapat masuk. HR mengikuti cakupan organisasinya dan pembatasan lokasi pada grant. Muat ulang konfigurasi kedua proses setelah mengubah izin. Masuk kembali untuk memperbarui menu.
4. Gunakan `PHOTO_EXPORT_KEY` Fernet dari pengelola rahasia yang sama untuk kedua proses. Pertahankan kunci selama masih ada hasil aktif termasuk rekap penagihan. Siapkan faktor kedua web untuk verifikasi akses kata sandi.
5. Aktifkan profil Compose `photo-backups` dan layanan `backup-worker` bersama API dan web yang diperbarui. Alternatif proses mandiri adalah `python -m app.backups.worker`. Sediakan direktori sementara privat yang dapat ditulis dengan kapasitas sedikitnya satu bagian per pekerjaan aktif dan ruang tambahan. Worker harus tetap aktif untuk membersihkan berkas dan riwayat. Gunakan aturan siklus hidup R2 khusus `backups/` untuk menanggulangi unggahan yatim akibat gangguan. Beri kelonggaran untuk waktu pemrosesan sebelum hitungan 24 jam dimulai.
6. Di staging, uji akses akun berizin dan tanpa izin, pengunduhan multipart serta verifikasi ulang. Periksa ukuran disk, memori, throughput dan latensi absensi sebelum menaikkan kapasitas. Uji penghapusan dan pastikan sumber tetap ada.

## Batas awal

| Variabel | Nilai | Arti |
| --- | ---: | --- |
| BACKUP_WORKERS | 2 | Pekerjaan aktif global |
| BACKUP_ORG_WORKERS | 1 | Pekerjaan aktif per organisasi |
| BACKUP_QUEUE | 5 | Pekerjaan menunggu per organisasi |
| BACKUP_PARALLEL | 5 | Pembacaan bersamaan per pekerjaan |
| BACKUP_RETRIES | 3 | Pengulangan gangguan sementara |
| BACKUP_DAYS | 7 | Hari inklusif |
| BACKUP_PART_BYTES | 250000000 | Batas ZIP termasuk manifest dan enkripsi |
| BACKUP_TOTAL_BYTES | 5000000000 | Batas total per permintaan |

Pratinjau memakai ukuran yang tercatat. Ukuran ZIP nyata diperiksa kembali saat pengemasan. Bila batas total terlampaui, persempit pilihan lalu buat ulang. Worker menyimpan progres tiap ZIP yang terunggah. Pekerjaan tanpa kabar selama 30 menit dapat dilanjutkan setelah pemeriksaan ulang. Jika cakupan atau data berubah, buat ulang dengan pratinjau terbaru.

## Pemeriksaan hasil

- Buka **Riwayat Backup**. Jika sebagian gambar rusak atau gagal diambil, pilih **Coba Lagi** untuk memproses ulang atau **Lanjutkan Backup Sebagian** untuk menerima hasil yang tersedia. Tanpa foto berhasil tidak ada ZIP yang dapat diunduh.
- Simpan semua kata sandi setelah verifikasi ulang di pengelola kata sandi organisasi, terpisah dari ZIP. Setelah dihapus atau kedaluwarsa, kata sandi tidak dapat diminta kembali. Hanya pembuat yang masih berwenang dapat mengunduh atau mengakses kata sandi.
- **Unduh Semua** memproses bagian berurutan. Bila peramban membatasi unduhan, unduh per bagian. Simpan semua berkas tanpa mengganti nama di satu folder khusus bersama `checksums.sha256`. Jalankan `shasum -a 256 -c checksums.sha256` dari folder itu pada macOS.
- Buka setiap ZIP dengan pembaca AES-256. Periksa `manifest.csv` untuk status, jalur dan checksum tiap foto. Tanggal mengikuti penugasan termasuk shift malam. Jika patroli tanpa rute, kolom `date_source` menandai pemakaian tanggal pemotretan setempat. Untuk aktivitas kebersihan tanpa waktu pemotretan, waktu catatan dipakai sebagai pengganti. Temuan mencakup laporan masalah kebersihan. Foto pemindaian patroli tetap dalam kategori Patroli.
- Sumber berasal dari referensi bukti R2 yang masih berlaku pada catatan aplikasi. Foto tanpa atribusi kontrak yang pasti dikecualikan. Bukti yang sudah dihapus sepenuhnya dari basis data tidak dapat dihitung. Registrasi wajah dan dokumen pribadi tidak disertakan.
- Akses hasil berhenti saat kedaluwarsa pertama antara 24 jam sejak siap dan retensi sumber, atau saat dihapus manual. Worker membersihkan objek dan kata sandi serta mempertahankan metadata hingga 90 hari. Audit mengikuti kebijakan organisasi. Semua salinan yang sudah diunduh berada dalam tanggung jawab organisasi.

Fitur ini membuat salinan independen setelah berkas diunduh dari R2. Pertahankan prosedur [backup infrastruktur](BACKUP_RESTORE_RUNBOOK.md) serta [batas distribusi foto](adr/0027-cadangan-foto-operasional.md).
