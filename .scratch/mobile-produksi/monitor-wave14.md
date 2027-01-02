# Tiket 32 · Pengiriman otomatis monitoring pada staging

**Cakupan lokal.** Runner pengujian Flutter dapat mengirim riwayat satu jendela yang sudah ditutup dengan sesi mobile yang sama. API menyimpan laporan privat dan pekerja PostGIS menerbitkan agregat ke sumber panel. Aplikasi karyawan biasa tidak mengimpor runner. Tidak ada SDK vendor, perubahan skema, layanan eksternal atau konfigurasi produksi yang diaktifkan.

## Persiapan operator

1. Ikuti [rencana dan retensi jurnal](monitor-wave13.md). Gunakan server staging terisolasi di balik HTTPS. API memerlukan APP_ENV staging, DEVICE_PROOFS_ENABLED aktif dan build yang sudah terverifikasi melalui pemeriksaan APK saat autentikasi. Tanpa verified_build yang cocok, kiriman ditolak. Stack staging dasar yang masih memakai HTTP dan pemeriksaan nonaktif belum memenuhi prasyarat ini.
2. Sediakan MOBILE_PILOT_INBOX sebagai direktori privat absolut mode 0700, terpisah dari MOBILE_PILOT_EXPORT_DIR, di luar jalur publik. API dan pekerja harus memakai direktori sumber yang sama. Berikan akses tulis keluaran hanya kepada pekerja. Jangan membuka akses berkas privat di web atau memasukkannya ke repositori.
3. Gunakan sumber server dan manifest privat menurut [kontrak gelombang 12](feed-wave12.md). Untuk jalur HTTP tambahkan binding berupa UUID pengikatan aktif di setiap peserta manifest privat. Catat employee, namespace, site dan build yang disahkan. Satu namespace unik per peserta per jendela. Jangan mengambil nama akun atau izin dari kiriman. Pertahankan manifest hingga seluruh kiriman dan rekonsiliasi selesai.
4. Pada host pekerja staging gunakan akun PostgreSQL baca terbatas dan dependensi proyek. Jalankan [pekerja](../../scripts/pilot_feed.py) selama jendela pengujian. Ulangi cohort untuk setiap kelompok yang diotorisasi.

```sh
APP_ENV=staging .venv/bin/python -m scripts.pilot_feed --database --participant-windows --watch \
  --organization "$ORG" --cohort "$SITE/$BUILD" --source "$PRIVATE" --output "$REPORTS"
```

Pekerja memeriksa masukan setiap sepuluh detik. Saat sumber belum lengkap, keluaran lama tetap ada sampai kedaluwarsa. published=false atau metrics_hold=true menahan keputusan. Panel memakai data maksimal lima menit. Agregat diagnostik tepercaya dan bukti pemulihan tetap harus disediakan secara independen.

## Runner Android

Dalam runner yang sudah mendapat izin gunakan [PilotVault](../../mobile/tool/pilot_vault.dart) dan openWindow menurut gelombang 13. Gunakan kembali rencana setelah perpindahan sesi dengan pengikatan yang sama. Contoh dua segmen berikut menunggu operasi pengajuan serta pemulihan antrean. Tangani hasil luring yang diharapkan di dalam operasi pengujian.

```dart
await (await openWindow()).captureAndDeliver(0, runOfflineSubmission);
await (await openWindow()).captureAndDeliver(1, () async {
  await repository.syncPending();
}, eligibleSync: observedRecoveryTimes);
```

Hanya segmen terakhir yang memicu pengiriman. Runner harus tetap berjalan sampai batas akhir jendela. Jika aplikasi berhenti setelah segmen terakhir selesai, lanjutkan pengiriman dengan `await (await openWindow()).deliverWhenClosed(eligibleSync: observedRecoveryTimes)`. Jangan mengulangi transaksi untuk memperoleh tanda terima. Pertahankan nilai waktu pemulihan yang sama. Laporan tanpa pengukuran waktu pemulihan memakai peta kosong.

Pengiriman mengikuti ApiClient dengan HTTPS, tanpa pengalihan, pengikatan akun dan pemeriksaan ulang sesi saat refresh. Gangguan sementara mendapat paling banyak empat percobaan ulang setelah jeda 2, 4, 8 dan 16 detik dalam batas lima menit. Penolakan permanen, perbedaan tanda terima dan pergantian akun menghentikan pengiriman. Bersihkan jurnal sesuai prosedur gelombang 13. Tidak ada penjadwal sistem ketika proses Android dimatikan.

## Kontrol server

[Rute](../../app/api/v1/endpoints/pilot_window.py) POST /api/v1/devices/pilot-window hanya terpasang pada staging dan test. Header X-Pilot-Window membawa namespace. Body berupa byte UTF-8 bertipe application/octet-stream, maksimum 4 MiB. Server memeriksa organisasi terautentikasi, peserta, keluarga token, perangkat aktif, build, pegawai dan penempatan kantor. Pengguna web tidak dapat mengirim jendela. [Penerima bersama](../../app/services/pilot_receive.py) memeriksa ulang rencana sebelum menyimpan, mengembalikan SHA-256 untuk kiriman identik dan menolak isi berbeda. Tanda terima mengonfirmasi penyimpanan byte. Keberhasilan absensi tetap ditentukan oleh rekonsiliasi server. Akses ke panel tetap lewat pemeriksaan kewenangan admin.

## Hasil uji otomatis

- [Flutter](../../mobile/tool/pilot_vault_test.dart) lulus 24 tes jurnal, segmen dan repository. Analyzer bersih. Transport Dio tiruan memeriksa URL, header autentikasi, pengiriman setelah penutupan, isi byte yang identik saat kegagalan sementara, penolakan 403 dan pembatalan setelah akun berubah.
- Delapan tes Python lulus untuk penerima, penggabungan dan formatter lintas bahasa.
- [Sebelas tes PostGIS](../../tests/test_pilot_sources.py) termasuk [pengujian ekspor](../../tests/test_pilot_feed.py) lulus dengan dua peringatan deprekasi. Tes baru memakai login perangkat bertanda tangan, menyiapkan metadata build terverifikasi sintetis di fixture, mengirim byte melalui TestClient, menjalankan satu iterasi pekerja yang sesungguhnya dan membaca endpoint panel. Pengguna mobile ditolak di panel dan admin melihat 99,5% sesi bebas crash dari 200 sesi sintetis. Laporan timeout tetap menahan keputusan. Angka ini hanya untuk menguji penyajian.

```sh
(cd mobile && dart analyze tool/pilot_vault.dart tool/pilot_vault_test.dart)
(cd mobile && flutter test --no-pub --concurrency=1 -r expanded tool/pilot_vault_test.dart tool/pilot_segments_test.dart test/features/attendance/attendance_repository_test.dart)
.venv/bin/python -m unittest scripts.test_pilot_receive scripts.test_pilot_feed scripts.test_pilot_history_contract
bash -c "$(cat scripts/test-isolated.sh)" scripts/test-isolated.sh tests/test_pilot_sources.py tests/test_pilot_feed.py --show-capture=no
```

Koneksi TLS perangkat ke server, autentikasi build fisik, penyimpanan kunci Android, restart OS, pengamatan vendor dan latihan piket masih memerlukan bukti lapangan. Untuk menonaktifkan jalur, hentikan runner dan pekerja khusus ini lalu lepaskan MOBILE_PILOT_INBOX dari konfigurasi staging dan mulai ulang API staging sesuai prosedur operator.
