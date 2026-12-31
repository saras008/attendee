# Gelombang 6 · Promosi Redis dan pembangunan ulang replika

## Keputusan operator

Kedua Redis harus telah dijalankan ulang memakai versi ini sebelum latihan.
Gunakan volume lokal yang mendukung flock. Hentikan trafik, proses penulis,
dan akses ke primary lama. Isolasi daya atau jaringan melalui pengendali
independen dan cegah restart otomatis primary lama. Catat bukti tindakan
tersebut dan persetujuan DBA. Pemeriksaan lokal hanya menerima konfirmasi
operator. Ia tidak dapat membuktikan isolasi mesin lain.

Redis mereplikasi secara asinkron. Bandingkan ID dan offset dengan catatan
terakhir primary. Jika berbeda atau tidak tersedia, minta keputusan pemilik
tentang risiko kehilangan perubahan fitur dan penghitung pembatasan akses.
Pastikan rencana peralihan PostgreSQL dan jalur absensi alternatif siap.

## Promosi pada mesin secondary

1. Gunakan proyek Compose secondary lama. Redis secondary harus masih hidup,
   pernah lulus healthcheck pada proses yang sama, sudah kehilangan koneksi
   primary dan selesai menulis AOF. Ambil checkpoint.

   ```sh
   docker compose exec -T redis sh /opt/cluster-redis.sh checkpoint
   ```

2. Simpan keluaran dua baris REDIS_FAILOVER_ID dan REDIS_FAILOVER_OFFSET.
   Jika checkpoint gagal, periksa status replikasi dan persistensi. Jangan
   membuat bukti secara manual. Checkpoint batal jika healthcheck mendeteksi
   koneksi pulih, Redis dimulai kembali atau umur bukti melebihi 15 menit.
   Hentikan Redis secondary secara bersih dan pastikan status berhenti
   normal. Simpan salinan volume untuk pemulihan dan cek namanya.

   ```sh
   docker compose stop -t 120 redis
   docker compose ps -a redis
   docker inspect --format '{{range .Mounts}}{{if eq .Destination "/data"}}{{.Name}}{{end}}{{end}}' "$(docker compose ps -aq redis)"
   ```

3. Ekspor nama volume yang telah diverifikasi sebagai REDIS_VOLUME, kedua
   nilai checkpoint, PRIMARY_BIND_IP dan REPLICA_BIND_IP sesuai topologi
   lama. Tetapkan FENCED_PRIMARY_IP secara terpisah dari bukti isolasi.
   Perintah berikut hanya mengubah penanda volume sesudah pemeriksaan.
   Tidak perlu menyertakan kata sandi, sertifikat atau berkas .env.

   ```sh
   docker volume inspect "${REDIS_VOLUME:?}" >/dev/null &&
   docker run --rm --network none --read-only \
     --mount "type=volume,src=$REDIS_VOLUME,dst=/data" \
     --mount "type=bind,src=$PWD/docker/cluster-redis.sh,dst=/opt/cluster-redis.sh,readonly" \
     -e CLUSTER_NODE=secondary -e PRIMARY_BIND_IP -e REPLICA_BIND_IP \
     -e FENCED_PRIMARY_IP -e REDIS_FAILOVER_ID -e REDIS_FAILOVER_OFFSET \
     --entrypoint sh redis:7.4-alpine /opt/cluster-redis.sh promote
   ```

4. Jika gagal, pertahankan isolasi dan investigasi. Jangan mengedit penanda
   volume, memperbaiki AOF secara otomatis atau memakai volume kosong pada
   primary pengganti. Jika berhasil, pertahankan volume hasil promosi saat
   menjalankan primary pengganti. Perbarui alamat, firewall dan sertifikat
   TLS dengan SAN DNS redis. Pastikan hanya satu primary aktif.
5. Buat replika baru memakai volume kosong yang berbeda. Pertahankan
   volume primary lama dalam keadaan offline. Verifikasi peran dan
   sinkronisasi kedua layanan, status fitur, penghitung lintas node serta
   heartbeat API baru sebelum mengembalikan trafik.

## Bukti lokal

Latihan `sh scripts/test-cluster-redis.sh` memakai Redis 7.4 sementara
dengan TLS, jaringan privat Docker dan data sintetis. Tidak ada port host.
Latihan memeriksa penolakan promosi saat volume masih aktif, jaringan
terbuka, konfirmasi isolasi hilang, offset berbeda, bukti kedaluwarsa, AOF hilang atau peran sudah berubah.
Ia juga memeriksa pemulihan AOF, penulisan pada primary baru, replikasi
data awal dan baru ke replika pengganti serta penolakan tulis di replika.
Pengujian pada dua mesin fisik dan verifikasi isolasi eksternal masih terbuka.
