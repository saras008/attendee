# Gelombang 13 · PostgreSQL untuk dua host identik

Profil `CLUSTER_CAPACITY_PROFILE=32cpu128gb` harus sama pada kedua host. Entrypoint `docker/cluster-db.sh` meneruskan operasi ke `docker/receipt.sh` yang menyusun opsi PostgreSQL sebelum memilih primary atau replica. Opsi tersebut juga berlaku ketika replica dipromosikan dan setelah dibuat ulang sebagai primary. Nilai bawaan `standard` mempertahankan konfigurasi lama. Instalasi receipt di luar cluster tidak memakai profil ini.

| Kelompok | Nilai awal untuk staging |
|---|---|
| Koneksi | 160 termasuk cadangan PostgreSQL |
| Buffer | shared_buffers 16 GiB, effective_cache_size 28 GiB |
| Operasi kueri | work_mem 4 MiB, hash_mem_multiplier 1,5 |
| Pemeliharaan | maintenance_work_mem 256 MiB, autovacuum_work_mem 128 MiB |
| Paralelisme | empat worker paralel, satu per gather, dua untuk pemeliharaan |
| NVMe | effective_io_concurrency 128, random_page_cost 1,25 |
| WAL | min_wal_size 2 GiB, max_wal_size 8 GiB, retensi slot primary tetap 4 GiB |

`effective_cache_size` merupakan estimasi untuk planner. `work_mem` berlaku per operasi dan worker. Satu kueri dapat memakai beberapa alokasi. Pantau memori kontainer dan blok sementara dengan beban laporan, backup serta autovacuum bersama trafik pengguna. `max_wal_size` mengatur pemicu checkpoint dan dapat terlampaui. Pantau ruang bebas, laju WAL serta keterlambatan replica agar slot tidak kehilangan WAL yang diperlukan. Konfigurasi ini tidak menonaktifkan fsync, full page writes, sinkronisasi commit atau TLS.

## Peralihan profil

1. Periksa konfigurasi aktual kedua server. Rencanakan pemeliharaan jika perlu restart. Untuk menaikkan max_connections dari 100 ke 160, mulai dengan standby. Tunggu standby streaming kembali dan konfirmasi nilai sebelum mengubah primary.
2. Verifikasi kedua server memakai profil yang sama. Setelah itu naikkan anggaran koneksi aplikasi. Periksa saat dua host aktif dan saat hanya satu host melayani permintaan. Sertakan ruang untuk operator, migrasi, replikasi, tugas latar dan proses yang tumpang tindih ketika restart.
3. Saat menurunkan batas, kecilkan pool aplikasi dahulu. Turunkan primary, tunggu standby memutar ulang WAL setelah perubahan lalu turunkan standby. Jangan mempromosikan host yang belum selesai sinkronisasi.

Gunakan SQL baca saja berikut untuk mencatat nilai aktif pada kedua database.

```sql
SELECT pg_is_in_recovery();
SELECT name, setting, unit, source, pending_restart
FROM pg_settings
WHERE name IN (
  'max_connections', 'shared_buffers', 'effective_cache_size',
  'work_mem', 'hash_mem_multiplier', 'maintenance_work_mem',
  'autovacuum_work_mem', 'max_parallel_workers',
  'max_parallel_workers_per_gather', 'max_parallel_maintenance_workers',
  'effective_io_concurrency', 'random_page_cost', 'min_wal_size',
  'max_wal_size', 'max_slot_wal_keep_size'
)
ORDER BY name;
```

## Verifikasi lokal

Sembilan tes `tests/test_cluster_postgres_profile.py` memeriksa argumen startup, mode promoted, keamanan, profil tidak dikenal dan kompatibilitas. PostgreSQL 16 native dalam kontainer terisolasi menerima opsi tuning melalui `postgres -C` pada direktori data sementara. Tes tidak menjalankan server dengan alokasi buffer 16 GiB. P95 dan pemakaian memori masih memerlukan verifikasi staging.
