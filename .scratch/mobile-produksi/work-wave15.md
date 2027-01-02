# Tiket 32 · Pengiriman jurnal dari WorkManager

Android staging memiliki target eksplisit `mobile/tool/pilot_work_main.dart`. Target menolak lingkungan selain staging HTTPS. Aplikasi biasa tetap memakai dispatcher sinkronisasi absensi. Target khusus mempertahankan sinkronisasi itu dan menambahkan pemulihan jurnal. Tidak ada pendaftaran peserta otomatis, perubahan server, vendor atau kredensial bawaan.

## Operasi staging terkontrol

Ikuti [persiapan server dan manifest](monitor-wave14.md). Pilih target Flutter `-t tool/pilot_work_main.dart` dengan konfigurasi staging resmi, atau teruskan `stagingDispatcher: pilotWorkDispatcher` ke `startEmployeeApp` dalam instrumentasi yang disetujui. Gunakan dispatcher ini pada setiap peluncuran selama pengujian. Target hanya memasang penangan tugas. Runner peserta yang telah disetujui tetap harus membuka PilotVault dan menjalankan pengambilan terencana seperti gelombang 14.

```dart
// Pasang sebelum segmen terakhir, ketika daftar eligible sudah diketahui.
await vault.scheduleDelivery(eligibleSync: eligible);
await vault.capture(index, submitOrSync);
```

Jika daftar baru tersedia setelah rekaman selesai, panggil scheduleDelivery sesudah capture. Bila proses berhenti sebelum pendaftaran berhasil, buka ulang rencana yang sama lalu ulangi **hanya** scheduleDelivery dengan parameter identik. Jangan mengulang absensi. Hindari penggunaan captureAndDeliver untuk rencana yang sudah dijadwalkan.

- WorkManager menyimpan pengenal buram, syarat jaringan tersambung dan jeda hingga penutupan. Pendaftaran unik memakai KEEP. Deskriptor tersimpan dalam slot AES-GCM terikat akun, perangkat, endpoint dan rencana. Token selalu dibaca ulang dari penyimpanan sesi, dengan penyegaran autentikasi yang sama seperti sinkronisasi biasa.
- Eksekusi dini meminta penjadwalan ulang. Jurnal tidak lengkap, perubahan kepemilikan, kegagalan integritas atau keterlambatan lebih dari lima menit menghentikan tugas tanpa kiriman. Transport memakai batas percobaan gelombang 14. Penyelesaian tugas OS bukan bukti penerimaan. Cocokkan penerimaan di server. Setelah tanda terima cocok, slot pekerjaan ditandai selesai. Bukti tetap mengikuti retensi jurnal. Bila pengiriman ambigu, gunakan deliverWhenClosed dalam jendela waktu yang sah dan periksa penerimaan server.
- Untuk menghentikan rencana, panggil discard pada vault asli. Tugas yang belum berjalan tidak menemukan deskriptor dan berhenti. Kiriman yang sudah mencapai server mengikuti prosedur retensi server.

## Verifikasi lokal

Dart analyzer bersih untuk enam berkas terkait. 31 pengujian lulus, termasuk enam kasus baru mengenai pemulihan, pengikatan perangkat, eksekusi ulang, penghapusan, kerusakan, keterlambatan, segmen belum lengkap dan pengenal tidak sah.

```sh
cd mobile
flutter test --no-pub --concurrency=1 -r expanded tool/pilot_vault_test.dart tool/pilot_segments_test.dart test/core/sync/background_refresh_test.dart test/features/attendance/attendance_repository_test.dart
```

Pengujian memakai adapter jaringan, waktu, penjadwal dan penyimpanan kunci simulasi. Belum membuktikan eksekusi native Android setelah penghentian proses atau reboot, ketepatan waktu saat Doze, TLS staging dan autentikasi perangkat nyata. Verifikasi pengiriman dan sinkronisasi absensi paralel pada UAT. Jika OS melewatkan batas lima menit, laporkan jendela tidak lengkap.
