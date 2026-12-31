# Gelombang 6 · Pemulihan terpadu

[Runbook](../../../docs/CLUSTER_FAILOVER.md) dan [pemeriksa](../../../scripts/check_cluster_promotion.py) mengikat kandidat primary ke volume standby yang ada. Pemeriksa membandingkan konfigurasi dan metadata, tanpa mengubah layanan. Jalur promosi operator pada server nyata belum dijalankan.

Latihan gabungan Docker di satu mesin memakai dua alamat privat dan empat layanan data sintetis. Percobaan awal gagal karena sertifikat uji memakai nama penerbit yang sama. Setelah identitas diperbaiki, marker kedua layanan tersedia sebelum dan setelah promosi. Penulisan baru terverifikasi 12,4 detik setelah awal penghentian primary, dan kedua replika baru membaca perubahan setelah 28,2 detik total. Angka satu latihan ini tidak mencakup keputusan operator, backup, pemulihan aplikasi atau latensi antarmesin. Tidak ada jaminan durasi pemulihan atau kehilangan data nol.

65 uji terarah backend dan Compose serta 3 uji frontend lulus. [PostgreSQL](w6-db.md), [Redis](w6-redis.md) dan [HAProxy](w6-lb.md) juga diuji terpisah. CI recovery kini memuat latihan tersebut. Eksekusi CI remote, isolasi daya, LB dan S3 nyata, kegagalan jaringan asimetris, pemulihan dari backup luar host, beban, audit dependensi dan persetujuan rilis masih terbuka.
