# Tiket 05 — verifikasi Android fisik

31 Desember 2026, 21.21 WIB · Persiapan oleh Codex · Tertahan sebelum pemasangan. ADB melaporkan nol perangkat. Hasil emulator di [laporan awal](verification-05.md) dicatat terpisah.

## Pemeriksaan awal

- [APK staging ARM64](../../dist/mobile/ticket-05/reminders/staging-reminders-debug.apk) dan manifes lulus pemeriksaan SHA-256. Seluruh 266 masukan cocok. Paket com.smartattendance.employee.staging.
- Port lokal 18080, /health/live dan /health/ready memberikan HTTP 200. Pemeriksaan scripts/staging.sh verify mengonfirmasi isolasi database staging, Redis dan volume foto lokal.
- Saat terhubung, catat model, versi Android, zona waktu lokasi dan perangkat, status izin notifikasi, alarm presisi, penghemat daya serta pembatasan aplikasi sebelum perubahan. Gunakan akun dan penugasan uji. Jangan lampirkan nomor seri, koordinat, foto, token atau log mentah.

## Sambungan dan alat diagnostik

Mac mengenali I2213 melalui MTP, lalu PTP. Antarmuka USB kelas 6 terlihat, sedangkan ADB belum tersedia saat pemeriksaan ulang. Server ADB sementara juga tidak mendeteksi ponsel. Belum ada perubahan daya atau reboot.

Server staging menonaktifkan BIOMETRIC_ENABLED dan ATTENDANCE_EVIDENCE_ENABLED. [APK diagnostik ARM64](../../dist/mobile/ticket-05/physical/physical05-debug.apk) memakai ID com.smartattendance.employee.physical05. APK memakai sumber kamera depan, GPS dan alarm proyek pada layar diagnostik tersendiri. Tidak ada izin Internet. Uji ini tidak mengesahkan verifikasi identitas, geofence server, penggajian atau alur shift nyata.

- Ambil tiga foto objek tanpa wajah atau informasi pribadi. Periksa dimensi dan ukuran setiap frame. Hasil GPS hanya mencatat waktu, akurasi dan indikator simulasi.
- Slot tunggal menggunakan akhir shift sintetis sehingga pemicu terpilih terjadi 90 detik kemudian. Uji reboot memberi waktu tujuh menit hingga pengingat pertama. Setelah reboot buka kunci sebelum pemicu tanpa membuka APK. Shift malam sintetis berakhir pukul 00.30 hari berikutnya menurut waktu perangkat, sehingga targetnya 00.15, 00.45 dan 01.30.
- Catatan privat physical05.txt berisi hasil sensor, boot dan waktu pemanggilan notifikasi. Cocokkan dengan notifikasi Android yang benar-benar tampil. Pengiriman oleh aplikasi saja belum membuktikan tampilan pada layar.
- [Pembuatan salinan](physical-05/prepare.py) dan [layar uji](physical-05/main.dart) dijalankan dari akar proyek dengan direktori tujuan baru.

```sh
work=$(mktemp -d)
python3 .scratch/mobile-produksi/physical-05/prepare.py "$work/mobile"
cd "$work/mobile"
flutter pub get --offline --enforce-lockfile
flutter analyze --no-pub lib/main.dart
flutter build apk --debug --no-pub --target-platform android-arm64 --dart-define=APP_ENV=staging --dart-define=API_BASE_URL=http://127.0.0.1:18080/api/v1 --dart-define=DEVICE_PROOFS_ENABLED=true --dart-define=DEVICE_REPLACEMENT_ENABLED=true
```

## Lembar hasil

| Kasus | Kriteria yang diamati | Aktual |
| --- | --- | --- |
| GPS | Izin ditolak lalu dipulihkan. Ukur durasi pencarian sejak izin diberikan, batas 30 detik. Catat akurasi, jarak relatif dan keputusan server sesuai radius lokasi uji. | Belum diuji |
| Kamera | Izin ditolak lalu dipulihkan. Uji cahaya rendah, pemulihan, foto ulang dan tantangan dengan peserta uji yang menyetujui. Pisahkan uji kamera dari validasi akurasi wajah. | Belum diuji |
| Hemat baterai | Aktifkan penghemat daya, konfirmasi status sistem, tutup aplikasi secara normal dan matikan layar. Catat waktu aktual tiap pemberitahuan dan selisih detik dari target. | Belum diuji |
| Reboot | Setelah persetujuan, reboot dengan alarm mendatang. Buka kunci tanpa membuka aplikasi. Pastikan slot tersisa terpasang dan terkirim sekali. Pulihkan adb reverse tcp:18080 tcp:18080 sebelum sinkronisasi. | Belum diuji |
| Shift malam | Gunakan shift staging yang melintasi tengah malam setempat. Cocokkan tanggal tugas dan satu catatan masuk/pulang. Jangan ubah jam sistem. | Belum diuji |
| Pembatalan | Pada sesi uji terpisah, pulang sebelum alarm berikutnya. Pastikan notifikasi hilang, alarm tersisa nol dan tidak muncul kembali. | Belum diuji |

| Akhir shift dan zona | Target | Waktu aktual | Selisih detik | Jumlah |
| --- | --- | --- | --- | --- |
| — | −15 menit | — | — | — |
| — | +15 menit | — | — | — |
| — | +60 menit | — | — | — |

Gunakan penugasan uji tanpa dampak penggajian yang mengizinkan pengamatan hingga +60 menit. Setelah selesai, pulihkan pengaturan awal dan penerusan port yang diubah untuk uji. Jangan menandai lulus tanpa hasil terukur.
