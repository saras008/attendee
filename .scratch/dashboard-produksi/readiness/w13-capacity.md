# Gelombang 13 — kapasitas dua host identik

[Konfigurasi, aktivasi, promosi dan rollback](../../../docs/CLUSTER_32CPU.md) untuk 32 vCPU, RAM 128 GB dan NVMe 1 TB per host. Profil standar tetap tersedia. Lihat [API](w13-api.md), [PostgreSQL](w13-postgresql.md) dan [PgBouncer](w13-pgbouncer.md).

Compose diuji dengan data sintetis untuk primary, secondary dan promosi, dengan dan tanpa Caddy, akses langsung atau PgBouncer. Redis diuji pada kedua profil dengan TLS, ACL, replikasi, promosi terkendali dan pembangunan ulang. Pemeriksaan kapasitas memakai metadata sintetis dalam tes lokal.

Tiket 105 dan 106 tetap terbuka. Perlu hasil dua host staging, generator beban terpisah, pemantauan NVMe, antrean pool, failover dan pengukuran TLS. Tahan rilis sampai p95 ≤ 1 detik pada 1.000 concurrent dan nol galat terbukti bersama syarat rilis lain.

Verifikasi lokal menghasilkan 117 tes lulus dan dua tes integrasi dijalankan terpisah. Keduanya lulus. Redis menerima 700 dan membatasi 300 dari 1.000 percobaan sesuai aturan. PgBouncer memproses 1.000 transaksi per rute dengan 8 engine × 4 koneksi pada TLS sintetis. Angka transaksi ini tidak mengukur 1.000 permintaan HTTP serentak.
