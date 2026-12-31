# Gelombang 6 · Promosi PostgreSQL terkendali

Promosi memerlukan persetujuan operator dan isolasi independen primary lama. Dua host yang terpisah oleh gangguan jaringan tidak dapat memastikan sendiri bahwa host lain sudah berhenti menulis. Jangan melakukan promosi otomatis berdasarkan probe atau timeout.

## Sebelum insiden

- Rekam identitas database, timeline dan posisi WAL primary ke sistem terpisah. Gunakan akun DBA lokal untuk memeriksa `SELECT system_identifier, timeline_id, pg_current_wal_flush_lsn() FROM pg_control_system(), pg_control_checkpoint()`. Lacak status penerima WAL dan posisi replay di secondary.
- Siapkan salinan backup dan kunci di luar mesin. Verifikasi kemampuan pemulihan, kapasitas WAL dan penyediaan volume baru. Simpan konfigurasi primary untuk peran admin, pekerja, arsip dan migrasi di penyimpanan rahasia terpisah.

## Saat beralih

1. Tutup trafik kedua node. Hentikan semua penulis termasuk pekerja dan administrasi. Jika primary masih dapat diakses, rekam posisi WAL terakhir sesudah pengosongan antrean. Tunggu replay mencapai posisi itu. Isolasi primary lama melalui kontrol independen yang juga mencegahnya hidup kembali. Simpan bukti isolasi.
2. Di secondary yang masih memakai konfigurasi awal, `docker compose exec -T postgres sh /opt/receipt.sh promotion-status` menghasilkan tiga kolom berupa identitas sistem, timeline checkpoint dan LSN terakhir yang diputar ulang. Pastikan identitas dan timeline sesuai catatan independen. Periksa potensi kehilangan transaksi bersama DBA. Jangan menyimpulkan semua WAL sudah diterima dari tidak adanya selisih replay lokal. Status tidak tersedia jika replay dijeda atau belum menerima WAL pada sesi ini.
3. Hanya setelah persetujuan, perintah internal `sh /opt/receipt.sh promote FENCED-<IP_PRIMARY_LAMA> <ID> <TIMELINE> <LSN>` di container PostgreSQL standby memeriksa ulang posisi, menolak primary yang masih merespons dan menolak penerima WAL yang masih aktif. Gunakan orkestrasi operator untuk mengoordinasikan langkah ini dengan Redis. Jika hasil meragukan, pertahankan isolasi dan periksa status kedua database. Jangan membuat penanda promosi secara manual.
4. Catat nama volume secondary yang telah diverifikasi. Setelah promosi, gunakan konfigurasi primary dengan IP baru dan sertifikat yang sesuai. Tambahkan `docker-compose.cluster-promoted.yml` paling akhir pada `COMPOSE_FILE`. Tentukan `PROMOTED_POSTGRES_VOLUME` dan `PROMOTED_REDIS_VOLUME` dari volume aktual secondary. Overlay menetapkan `PGDATA=/var/lib/postgresql/data/replica` dan menggunakan kedua volume eksternal tanpa membuat salinan kosong. Proses menolak direktori root yang berisi replika. Jalur promosi memerlukan penanda pada volume yang sesuai identitas database dan alamat baru. Kegagalan di antara promosi dan penyimpanan penanda memerlukan pemeriksaan DBA.
5. Pertahankan volume lama secara offline untuk rekonsiliasi. Gunakan volume baru kosong terpisah untuk membangun standby baru dari primary hasil promosi. Pastikan slot tersedia, streaming TLS aktif, replay maju dan layanan pulih sebelum trafik dibuka. Jangan mengaktifkan primary lama untuk mengembalikan peran. Peralihan berikutnya mengikuti pemeriksaan yang sama.

## Bukti lokal

`python3 scripts/drill_receipt_tls.py --cluster` lulus menggunakan PostGIS 16 sementara di jaringan internal Docker, tanpa port host dan tanpa volume proyek. Uji menolak promosi saat primary aktif, pengakuan isolasi salah, ID, timeline atau LSN tidak cocok, promosi berulang dan jalur PGDATA keliru. Database hasil promosi mempertahankan baris lama, menerima penulisan baru, membuat slot baru dan berhasil dimulai ulang. Replika baru memuat kedua baris melalui streaming TLS pada timeline 2. Lima pengujian `tests.test_receipt_stack`, pemeriksaan sintaks shell dan Ruff lulus.

Simulasi menghentikan container primary secara terkendali. Gangguan antarpusat data, pemutusan daya, isolasi infrastruktur fisik dan pemulihan produksi masih perlu diuji serta dicatat secara independen.
