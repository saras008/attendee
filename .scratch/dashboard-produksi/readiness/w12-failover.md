# Gelombang 12 · Promosi PostgreSQL dan Redis

Latihan data lokal lulus pada 1 Januari 2027 WIB. Jalankan dari akar proyek dengan `.venv/bin/python scripts/drill_cluster_failover.py`. Lihat [prosedur operator](../../../docs/CLUSTER_FAILOVER.md) dan [skrip latihan](../../../scripts/drill_cluster_failover.py).

Dua pasangan PostgreSQL dan Redis memakai satu jaringan Docker internal, sertifikat sementara, data sintetis dan volume terpisah. Skrip membentuk layanan dari Compose tanpa port host. Kedua replika memuat penanda awal sebelum penghentian terkendali penulis A. Skrip mengisolasi penulis lama, memeriksa posisi replikasi, mempromosikan B dengan volume lama B, menguji pembacaan dan penulisan lalu membangun replika baru untuk A pada volume kosong.

| Peristiwa yang diverifikasi | Waktu sejak mulai isolasi A |
|---|---:|
| PostgreSQL dan Redis di B mempertahankan kedua penanda dan menerima perubahan | 11,7 detik |
| Replika baru di A sinkron dan membaca perubahan dari B | 24,8 detik |

Waktu kedua mencakup promosi. Penanda dibuat sebelum gangguan dan sesudah promosi. Tidak ada penulisan selama isolasi, sehingga latihan ini belum mengukur kehilangan transaksi dalam penerbangan, ketersediaan API, batas RPO/RTO layanan, P95 atau nol galat pada 1.000 permintaan.

Docker menjalankan dua vCPU pada host aarch64. Kedua kontainer PostgreSQL melaporkan `uname -m` x86_64 dengan image hasil build amd64 dan PostgreSQL 16.4. Pemeriksaan tag lokal `postgis/postgis:16-3.4` memberi metadata arm64, tetapi menjalankan tag tersebut juga melaporkan x86_64. Validasi arsitektur biner saat runtime tetap diperlukan untuk mengakui hasil PostgreSQL native. Pengujian ini tidak mengubah layanan staging atau produksi.

## Verifikasi staging yang tersisa

- Jalankan pada dua mesin staging berbeda dan generator eksternal. Verifikasi identitas primary, timeline, WAL, offset Redis serta replikasi balik. Pastikan bukti isolasi independen dan persetujuan operator tersedia sebelum promosi.
- Pisahkan hilangnya satu backend web saat penyimpanan sehat dari hilangnya penulis database. Pada kasus kedua, ikuti prosedur penghentian trafik dan pemulihan. Catat jeda layanan dan seluruh respons gagal selama pemulihan. Jangan menyatakan permintaan yang hanya berhasil setelah pengulangan sebagai sukses tanpa galat.
- Rekonsiliasi transaksi sintetis yang telah dikonfirmasi dengan data setelah promosi, termasuk absensi dan SOS. Ukur hingga kedua API siap, kemudian uji ulang p95 per rute.

## Pengulangan dengan PostgreSQL native

Setelah membangun image uji sesuai [prosedur](../../../docs/PERFORMANCE_TESTING.md), jalankan `.venv/bin/python scripts/drill_cluster_failover.py --native`. Dua kontainer PostgreSQL 16.16 melaporkan aarch64 dari SELECT version(). Skrip entrypoint dan receipt klaster dipasang hanya-baca. Latihan berhasil mempertahankan kedua penanda, menerima perubahan pada primary baru dalam 9,4 detik dan memverifikasi replika balik dalam 23,8 detik sejak isolasi. Durasi termasuk perintah Docker dan polling. Tidak ada permintaan API serentak. Jangan menganggap angka ini RTO produksi.
