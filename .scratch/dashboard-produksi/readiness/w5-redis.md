# Gelombang 5 · Redis dua host

Kedua API memakai Redis primary untuk pembatasan permintaan, status
pemeliharaan dan fitur. API primary memakai nama Docker `redis`, API
secondary memakai IP privat primary. Hanya primary menerbitkan port 6379.
Firewall host dan jaringan harus membatasi akses ke IP privat secondary.
Gunakan CA khusus pasangan host ini, sertifikat berbeda dengan SAN IP
privat masing-masing dan SAN DNS `redis` pada primary. Ikuti format
`DB_TLS_*_B64` yang sama dengan PostgreSQL. Aplikasi memeriksa rantai
sertifikat dan nama server. Jangan mengandalkan pengecekan SAN oleh
protokol replikasi Redis.

Gunakan dua nilai acak berbeda untuk `REDIS_PASSWORD` dan
`REDIS_REPL_PASSWORD`, masing-masing 32–128 karakter alfanumerik,
garis bawah atau tanda hubung. Samakan pasangan ini di kedua host.
[ACL Redis](https://redis.io/docs/latest/operate/oss_and_stack/management/security/acl/)
memisahkan perintah aplikasi dari replikasi. Kredensial dan kunci di
`.env` tetap bisa dibaca operator Docker. Batasi akses berkas dan daemon.
Proses Redis membaca konfigurasi dari tmpfs dan menyimpan AOF pada
volume lokal dengan fsync setiap detik. Pantau kapasitas disk, galat
penulisan dan batas 384 MB dengan kebijakan noeviction.

## Pemulihan manual

[Replikasi Redis](https://redis.io/docs/latest/operate/oss_and_stack/management/replication/)
berjalan asinkron. Primary masih menerima penulisan ketika replikasi
putus, sehingga penghitung terbaru dan perubahan fitur bisa hilang.
Secondary harus terhubung dan selesai sinkronisasi untuk lulus healthcheck.
Kehilangan primary menghentikan layanan yang bergantung padanya.

1. Hentikan trafik dan proses penulis. Isolasi primary lama sepenuhnya
   dan pastikan tidak bisa hidup kembali. Selaraskan keputusan pemulihan
   dengan DBA PostgreSQL, termasuk toleransi kehilangan data.
2. Simpan bukti status replikasi terakhir. Siapkan lokasi salinan
   volume sebelum tindakan pemulihan.
3. Ikuti [prosedur promosi terkendali Gelombang 6](w6-redis.md).
   Ambil checkpoint sebelum menghentikan secondary. Jangan mengubah
   penanda volume secara langsung.
4. Perbarui peran, alamat, sertifikat SAN dan firewall sesuai topologi
   baru. Pastikan nama proyek dan volume tetap benar. Jalankan primary
   baru setelah prosedur PostgreSQL dipenuhi. Bangun ulang secondary
   dari volume kosong terpisah dan pertahankan salinan lama offline.
   Verifikasi status kedua Redis, kesiapan kedua API, pembatasan lintas
   node dan konsistensi fitur sebelum trafik dikembalikan.

## Verifikasi lokal

`scripts/test-cluster-redis.sh` lulus pada dua container Redis 7.4
sementara di jaringan internal tanpa port host. Cakupan meliputi TLS,
replikasi, transaksi pembatasan, akses fitur, penolakan tanpa autentikasi,
penolakan perintah dan kunci terlarang, replika hanya baca serta healthcheck
setelah primary berhenti. Simulasi juga memeriksa penolakan promosi
tanpa perubahan penanda, promosi offline setelah kedua proses berhenti,
pemulihan AOF dan kemampuan menulis pada primary baru. 47 uji konfigurasi Redis dan proses produksi
lulus dengan `pytest --noconftest tests/test_cluster_redis.py tests/test_production_process.py`.
Promosi gabungan PostgreSQL, Redis dan koneksi antarmesin produksi belum diuji.
