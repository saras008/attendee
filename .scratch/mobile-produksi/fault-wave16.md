# Gelombang 16 · Pemulihan absensi saat tanda terima bermasalah

Tiket 03 dan 30. Pada reproduksi awal, respons HTTP 200 dari batch lain dengan client_event_id yang sama membuat aplikasi menutup pengiriman dan membuang isi bukti lokal. Tes gagal pada pemeriksaan bahwa transaksi masih perlu dikirim.

[Pengirim Flutter](../../mobile/lib/features/attendance/data/attendance_sync_service.dart) kini memeriksa [kontrak API](../../app/attendance/schemas.py) dan [keputusan server](../../app/attendance/services/sync_service.py) untuk satu transaksi per batch. Pengirim mencocokkan batch_id, item_count satu, tepat satu hasil, client_event_id dan status pemrosesan. Penerimaan memerlukan status completed serta UUID event_id dan attendance_id yang valid. Penolakan eksplisit dengan status failed menghentikan pengulangan otomatis dan mempertahankan bukti untuk tinjauan manual sesuai retensi.

## Hasil lokal

[Uji pemulihan](../../mobile/test/core/sync/recovery_test.dart) menyimulasikan sepuluh respons rusak berturut-turut. Skenarionya meliputi batch lain, jumlah salah, status belum final, hasil kosong, dua hasil bertentangan, transaksi lain, ID kosong, boolean atau salah format, dan penolakan yang bertentangan dengan status batch. Setiap pembukaan ulang antrean menemukan bukti utuh dan transaksi masih menunggu.

Berikutnya, penulisan tanda terima yang sah dibuat gagal dengan FileSystemException. Antrean dibuka ulang dari berkas terenkripsi dan mengirim ulang muatan identik. Server simulasi mengembalikan duplicate yang sah. Isi bukti antrean dibersihkan setelah pencatatan berhasil. Siklus berikutnya tidak mengirim ulang. Seluruh 12 kiriman memakai satu muatan unik termasuk ID batch.

Analisis Dart pada tiga berkas perubahan bersih. 32 tes lulus, termasuk [regresi repositori](../../mobile/test/features/attendance/attendance_repository_test.dart) dan antrean. Jalankan dari akar proyek.

```sh
cd mobile
dart analyze lib/features/attendance/data/attendance_sync_service.dart test/core/sync/recovery_test.dart test/features/attendance/attendance_repository_test.dart
flutter test --no-pub -r expanded test/core/sync test/features/attendance/attendance_repository_test.dart test/features/attendance/attendance_sync_queue_test.dart
```

Dio dan penyimpanan kunci memakai simulasi. Berkas antrean memakai direktori sementara. Tidak ada komunikasi dengan server atau pengujian perangkat. Sebelum rilis, pastikan versi backend tujuan menyertakan kolom kontrak ini. Respons yang tidak lengkap membuat transaksi tetap menunggu hingga pemulihan atau batas retensi. Tidak ada perubahan skema, endpoint atau hak akses.
