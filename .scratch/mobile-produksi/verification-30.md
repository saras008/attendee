# Tiket 30 — penerimaan dan rekonsiliasi

31 Desember 2026 · Codex · basis 0bab090 beserta perubahan lokal. [Tiket](issues/30-penerimaan.md) · [Kontrak dan petunjuk operasi](../../docs/mobile-receipts.md) · [Progres](progress.md)

## Hasil lokal

Regresi backend lulus 48 tes dengan 30 peringatan deprecasi. Durasi suite 233,50 detik. Pengujian terarah yang diperkuat sesudahnya mencakup empat kasus absensi dan patroli serta dua kasus driver. Kasus yang dijalankan ulang tidak dijumlahkan lagi. Docker menggunakan PostGIS 16-3.5 sementara dan data sintetis. Tidak ada pengalihan atau perubahan database pengembangan maupun produksi.

| Kasus | Bukti |
| --- | --- |
| T06, respons hilang | Saat konfirmasi replika disimulasikan gagal setelah commit SOS, API menjawab 503. Pengulangan menemukan ID asli. [Tes SOS](../../tests/test_guard_routes.py) |
| T07, pengiriman ulang | Kegagalan penyimpanan absensi menghasilkan 503 dan pencarian batch 404. Setelah pulih dua permintaan serentak mendapat respons identik dengan status pending_review. Batch berubah ditolak 409. Isi peristiwa yang diubah pada batch lain ditolak altered_event. [Tes absensi](../../tests/test_attendance_continuity.py) |
| Konflik bidang lain | Perubahan catatan patroli, foto checklist dan SOS driver menghasilkan 409. Pengulangan pemulihan perjalanan yang sama oleh supervisor berwenang mengembalikan hasil semula. [Kebersihan](../../tests/test_cleaning_area_assignments_api.py) · [Driver](../../tests/test_driver_offline.py) |
| Penyimpanan | Simulasi S3 menolak pembacaan balik rusak dan digest unggahan salah. Penimpaan objek sementara tidak mengubah objek final. Mode ketat menolak penyimpanan lokal. [Tes penyimpanan](../../tests/test_receipt_durability.py) |
| T20, bagian rekonsiliasi | Replika fisik menerima WAL. Backup lama kehilangan satu batch dan diblokir. Kandidat dengan satu SOS diubah juga diblokir. Kandidat dari dump replika setelah enkripsi dan dekripsi lolos perbandingan dengan replika dan primary. Uji layanan SOS pascarestore mengembalikan ID asli lalu menolak isi berubah. [Latihan](../../scripts/receipt_drill.py) |

Worker membandingkan 23 tabel per 512 baris berdasarkan ID dan ringkasan seluruh isi, termasuk organisasi, penugasan dan referensi bukti. Rincian ada di [rekonsiliasi](../../app/backups/reconcile.py). Tanpa bukti ketahanan, [API](../../app/backups/receipts.py) menahan konfirmasi. Tidak ada perubahan skema.

## Reproduksi di akar proyek

Gunakan lingkungan Python proyek, Docker lokal dan image postgis/postgis:16-3.5 yang sudah tersedia. Skrip membuat sendiri target uji dan menolak target fixture yang tidak sesuai.

```sh
scripts/test-isolated.sh tests/test_receipt_durability.py tests/test_sync_presign_api.py tests/test_attendance_continuity.py tests/test_attendance_api.py::test_checkout_geofence_rejection_and_review_preserve_confirmed_check_in tests/test_attendance_api.py::test_site_geofence_reject_and_review_allow_safe_check_in_retry tests/test_guard_routes.py::test_sos_receipt_after_standby_timeout tests/test_guard_routes.py::test_checkpoint_scan_photo_is_persisted_with_storage_metadata tests/test_guard_routes.py::test_shift_operations_multiple_rounds_and_replacement tests/test_cleaning_area_assignments_api.py tests/test_photo_proofs.py tests/test_database_backups.py tests/test_sync_media_service.py tests/test_driver_offline.py
scripts/test-isolated.sh tests/test_attendance_continuity.py::test_signed_sync tests/test_guard_routes.py::test_checkpoint_scan_photo_is_persisted_with_storage_metadata
scripts/test-isolated.sh tests/test_driver_offline.py::test_driver_sos tests/test_driver_offline.py::test_supervisor_recovers_lost_device tests/test_receipt_durability.py tests/test_database_backups.py
scripts/test-isolated.sh --receipt-drill
docker compose -f docker-compose.yml -f docker-compose.prod.yml config --quiet --no-interpolate --no-env-resolution
```

Keluaran latihan yang disanitasi

```text
PASS blocked cutover: attendance_sync_batches
PASS blocked cutover: sos_events
PASS standby replay, encrypted backup, recovery and reconciliation
PASS restored SOS reuses original ID and rejects altered retry
```

## Batas penerimaan

Latihan menjalankan dua proses PostgreSQL dalam satu kontainer sementara. Skema dibuat dari model dengan penanda revisi uji. Satu SOS dibuat melalui API dan satu batch sintetis ditambahkan setelah backup pertama. Simulasi memakai pg_dump, vault, pg_restore dan fungsi rekonsiliasi, tanpa penggantian nama database aktif. Tidak semua tabel diisi. Replika kedua pada host terpisah, backup objek S3 nyata, retensi dan pemulihan kunci masih memerlukan verifikasi operator. Belum ada pengukuran dampak latensi, RPO atau RTO produksi.

[Tiket 03](verification-03.md) memiliki bukti backend lokal untuk T06 dan T07. Uji HP fisik dan P95 masih terbuka. [02](issues/02-perangkat.md) menunggu perangkat dan [29](issues/29-privasi.md) memerlukan keputusan privasi. [26](issues/26-pemulihan.md) mencakup latihan bencana lengkap. Sebelum rilis ikuti [panduan](../../docs/mobile-receipts.md), siapkan RECEIPT_STANDBY, DSN khusus worker, serta penyimpanan objek eksternal. Tidak ada deployment.
