# Penerimaan transaksi mobile dan pemulihan

Keputusan produk mengikuti [ADR 0039](adr/0039-penerimaan-bukti-mobile.md).
Penerimaan berarti server menyimpan transaksi dan dapat mencocokkannya kembali.
Absensi luring dapat tetap berstatus `pending_review`. Untuk SOS, penerimaan
server belum membuktikan petugas sudah menanggapi.

## Alur dan cakupan

Server menjalankan otorisasi dan validasi bisnis yang ada. Sesudah commit,
API membaca posisi WAL pada primary. Respons sukses baru dilepas setelah
satu replika fisik yang ditentukan telah menyimpan dan menerapkan WAL hingga
posisi tersebut. Posisi target tetap selama menunggu. Batas tunggu lima detik
mencakup perolehan koneksi. Ini berlaku untuk [daftar rute](../app/backups/receipts.py)
berikut.

| Transaksi | Acuan pemulihan dalam organisasi |
| --- | --- |
| Masuk, pulang, pengiriman darurat, batch dan pembacaan hasil batch | Karyawan, sesi atau penugasan, ID batch, ID peristiwa, kunci idempotensi, hasil, status pemeriksaan dan referensi artefak |
| Patroli, SOS petugas dan SOS driver daring | Karyawan, lokasi, ID pengiriman, jenis, waktu dan ringkasan isi. Patroli juga menyimpan penugasan dan referensi foto bila ada |
| Checklist, foto, temuan, material dan inspeksi | Penugasan area, pelaku, jenis, ID dan isi aktivitas |
| Sinkronisasi dan pemulihan perjalanan luring | Izin, karyawan, perjalanan, nomor urut dan ringkasan tangkapan bertanda tangan untuk langkah perangkat |
| Permintaan pemeriksaan foto | Organisasi, karyawan, sesi, nomor bukti, waktu pengambilan dan alasan |

Kirim ulang dengan ID dan isi yang sama saat respons hilang atau menerima
`503 receipt_pending`. Hormati `Retry-After`. Commit bisa sudah terjadi.
Biarkan bukti di perangkat sampai ada kepastian. Bila SOS belum terkonfirmasi,
hubungi petugas melalui telepon. Jangan membuat ID baru untuk melewati konflik.
Perubahan isi dapat menghasilkan 409 atau penolakan item `altered_event`.
Catat ID permintaan dan jenis kesalahan untuk pemeriksaan tanpa menyalin foto,
token atau koordinat ke log.

Catatan lama dapat kekurangan ringkasan isi. Batch lama hanya dapat memeriksa
daftar peristiwa jika tersedia. Absensi lama mengikuti pemeriksaan lama saat
ringkasan tidak tersedia. Pada patroli, kedua jenis SOS, checklist, foto dan temuan tanpa
ringkasan, arahkan konflik ke operator. Jangan menghapus antrean lama.

## Sebelum mengaktifkan

1. Siapkan replika PostgreSQL fisik pada host terpisah dari primary. Gunakan
   penyimpanan persisten, koneksi terlindungi dan slot fisik khusus. Samakan
   nama slot dengan `application_name` pada koneksi replikasi. Tetapkan nama
   itu sebagai `RECEIPT_STANDBY` di lingkungan Compose. API harus dapat
   membaca status slot dan posisi flush serta replay di primary. Pastikan
   koneksi API mengarah ke primary yang menerima transaksi.
2. Sediakan `RECEIPT_STANDBY_DSN` hanya untuk worker database melalui berkas
   privat `storage/database-backup/.env.receipts`. Gunakan DSN PostgreSQL
   untuk database aplikasi pada replika, akses baca tabel dalam
   [CRITICAL](../app/backups/reconcile.py) dan status penerima WAL. Verifikasi
   sertifikat host. Jangan memasukkan DSN ke repositori, aplikasi atau log.
3. Siapkan penyimpanan objek S3 di luar database dengan hak baca dan tulis
   terbatas. Verifikasi backup objek, retensi serta pemulihan kunci profil
   bersama penanggung jawab privasi. Tunggu kedaluwarsa URL PUT lama sebelum
   aktivasi. Presign menolak UUID versi 5 milik server. Objek patroli dan
   kebersihan dari unggahan langsung diperiksa terhadap SHA-256 lalu disimpan
   memakai kunci final terpisah. Penulisan melalui layanan bukti memeriksa
   kembali isi objek. Penyimpanan lokal ditolak dalam mode ini.
4. Aktifkan di staging dengan mengisi nama replika. Uji putus koneksi,
   keterlambatan replika, pengiriman ulang dan kegagalan baca objek. Pantau
   503, konflik, waktu respons, selisih posisi WAL dan ruang penyimpanan slot.
   Replika tertinggal dapat menahan WAL dan menghabiskan disk primary.
5. Produksi mewajibkan pemeriksaan ini. Tanpa nama replika, rute yang
   dilindungi mengembalikan 503 sebelum transaksi. Tanpa DSN pembanding,
   worker produksi menolak peralihan database. Pengembangan dan pengujian
   tanpa nama replika memakai alur biasa. Tidak ada migrasi skema.

Tiket 29 memperluas daftar pembanding ke register privasi, profil, template,
upaya dan audit biometrik. Tinjau kembali izin baca worker pada replika.
Ikuti [aturan penahanan dan penghapusan](mobile-privacy-validation.md).

## Saat memulihkan

Ikuti [runbook backup](BACKUP_RESTORE_RUNBOOK.md). Pertahankan Pre-Restore,
audit eksternal dan salinan terenkripsi di luar host. Replikasi juga meneruskan
kesalahan operator sehingga backup historis tetap diperlukan.

Worker menahan penulisan dan memverifikasi hak akses. Worker membandingkan
kandidat dengan replika streaming dalam transaksi baca konsisten lalu dengan
database aktif. Setiap halaman berisi paling banyak 512 pasangan ID dan SHA-256
dari seluruh baris dengan zona waktu UTC. Satu perubahan isi, baris tambahan
atau ID hilang membatalkan peralihan. Pemeriksaan ketat juga dapat menolak
perubahan status yang sah setelah waktu backup.

Jika ditolak, pertahankan database aktif dan arsip. Periksa tabel yang
dilaporkan pada salinan terisolasi sesuai hak organisasi. Cocokkan ID,
penugasan, hasil, status persetujuan dan hash foto dengan sumber terakhir
yang dapat dipercaya. Pulihkan kandidat baru dari backup yang lengkap,
Pre-Restore atau salinan replika yang sehat. Periksa objek sebenarnya dan
audit sebelum mencoba lagi. Worker membandingkan referensi dan hash dalam
database. Ia tidak mengunduh ulang setiap foto. Jika primary hilang, lakukan
pemulihan infrastruktur terlebih dahulu. Worker membutuhkan sumber aktif
yang dapat dikunci. Jangan mempromosikan kandidat yang belum diverifikasi.

Saat rollback aplikasi, tahan pengiriman jika jaminan penerimaan tidak tersedia.
Pertahankan slot, arsip, kunci dan antrean sampai rekonsiliasi selesai.
Jangan mematikan pemeriksaan untuk meloloskan backup lama.

## Latihan lokal

Jalankan `scripts/test-isolated.sh --receipt-drill` dengan image PostGIS lokal
dan lingkungan Python proyek. Skrip membuat dua proses PostgreSQL sementara
dalam satu kontainer, melakukan pg_dump, enkripsi dan dekripsi melalui vault,
pg_restore pada kandidat terpisah, pemeriksaan terhadap replika serta uji
ulang SOS setelah restore. Seluruh data sintetis. Latihan ini tidak mengukur
ketahanan dua host, RPO, RTO atau kapasitas penyimpanan produksi.
