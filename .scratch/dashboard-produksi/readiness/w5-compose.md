# Gelombang 5 · Compose dua server

[Runbook](../../../docs/CLUSTER_DEPLOYMENT.md) menggabungkan [API dan web](w5-app.md), [PostgreSQL](w5-db.md) dan [Redis](w5-redis.md). Templat per peran memilih stack khusus tanpa mengubah Compose pengembangan.

Verifikasi lokal menggunakan dua direktori sementara dengan .env sintetis, docker compose config, validasi Settings tiap proses, penolakan input salah dan checkout Git sementara. Build image preflight dan pemeriksaan tipe frontend lulus. Belum ada uji keseluruhan stack pada dua mesin, LB, S3, failover terpadu atau bukti rilis produksi. Status rilis tetap ditahan.
