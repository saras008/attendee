# Gelombang 4 · Kontrol deployment Docker Compose

1 Januari 2027 WIB · basis 0bab090 dengan perubahan lokal. Keputusan sementara tetap tahan rilis. Tidak ada deployment atau perubahan pada volume pengguna.

## Hasil integrasi

- [Konfigurasi API](w4-api.md) memisahkan proses migrasi dan API. [Provisioning database](w4-roles.md) memisahkan enam akun. Nama administrator PostgreSQL tetap attendance untuk kompatibilitas. Akses lintas organisasi pada layanan tertentu tetap memerlukan otorisasi server.
- [Replikasi](w4-replica.md) memerlukan dua host dengan akses peer privat dan TLS. Caddy menerima lalu lintas publik. Redis, API dan web tidak menerbitkan port host. Web tidak bergabung dengan jaringan database. Kontainer aplikasi memakai daftar variabel terbatas.
- [Peluncur](../../../scripts/production_compose.py) memeriksa berkas, kredensial, sertifikat, endpoint, struktur Compose, izin proses dan urutan migrasi. Mode check tidak menjalankan layanan. Initialize untuk cluster baru dan release untuk aktivasi memerlukan checkout bersih, revisi disetujui dan bukti hasil CI cabang main yang sesuai. Keaslian bukti dan pengesahan independen harus diperiksa operator. Release memeriksa kelengkapan serta usia cadangan. Proses berhenti jika salah satu tahap gagal. Perubahan yang sudah terjadi tidak otomatis dibatalkan.
- Worker terjadwal hanya beroperasi sebagai attendance_backup. Peralihan memerlukan permintaan dashboard aktif, proses admin sekali jalan serta tanda tangan penjaga rilis setelah rekonsiliasi. Perintah dan pemulihan terputus tercantum dalam [runbook](../../../docs/BACKUP_RESTORE_RUNBOOK.md).

## Verifikasi

`python -m pytest --noconftest -q tests/test_receipt_stack.py tests/test_production_compose.py tests/test_verified_cycle.py tests/test_cutover.py` meluluskan 38 uji dalam 1,35 detik, termasuk konfigurasi penuh sintetis, penolakan port API, kredensial ganda, bukti CI gagal, ketiadaan cadangan dan pemisahan worker restore. Pemeriksaan memakai berkas sementara dan Docker Compose config tanpa menjalankan layanan.

`scripts/test-isolated.sh tests/test_database_backups.py tests/test_service_monitor.py tests/test_health.py tests/test_guard_routes.py::test_sos_summary_retry_and_operator_lifecycle tests/test_tenant_isolation.py::test_hr_admin_cannot_create_employee_in_other_organization tests/test_security.py tests/test_config.py --show-capture=no` meluluskan 46 uji pada PostGIS sementara dalam 24,41 detik dengan peringatan deprekasi. Beberapa pengujian juga masuk laporan agen lain.

Latihan awal PostGIS 16-3.5 menemukan akses baca konfigurasi tiger belum tersedia untuk dump. Setelah hak baca dibatasi ke tabel konfigurasi terdaftar milik ekstensi PostGIS, dump, pemulihan, penerapan ulang hak dan pembacaan API lulus pada 16-3.5 dan 16-3.4. CI kini mencakup latihan peran dan TLS. Eksekusi CI hosted belum dibuktikan.

## Sebelum persetujuan

Ikuti [panduan produksi](../../../docs/PRODUCTION_DEPLOYMENT.md) dan [panduan replika](../../../docs/production-replica.md). Jangan membuka akses sampai pemindaian dependensi, target kinerja, alur staging penuh, pemeriksaan firewall antarhost, cadangan luar host, pemulihan dan persetujuan modul telah terpenuhi. Latihan lokal tidak mencakup migrasi volume lama dengan data pengguna, layanan produksi penuh ataupun perangkat fisik.
