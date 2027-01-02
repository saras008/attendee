# Gelombang 11 · Keputusan supervisor dan penyimpanan bukti

Basis mobile `26d28ea` dengan perubahan lokal. Uji host Flutter menggunakan data sintetis. Kontrak API dan skema tetap.

## Implementasi

- **36 · Supervisor.** [Layar review](../../mobile/lib/features/attendance/presentation/attendance_review_screen.dart) menggunakan `can_decide` per rekaman dari [API pending](../../app/attendance/api.py). Bila nilai hilang atau bukan `true`, kedua tombol keputusan dinonaktifkan. Status HR mengikuti `requires_hr`. Tinjauan darurat juga mensyaratkan petugas lain sebagai pengaju, jenis dan waktu kejadian yang dikenali, metode identifikasi, alasan dan bukti. Data tidak lengkap menampilkan petunjuk muat ulang. Otorisasi akhir tetap di server.
- Saat pemuatan gagal, layar menampilkan pesan aman dan tombol untuk mencoba lagi. Jika keputusan belum terkonfirmasi, aplikasi memuat ulang daftar tanpa mengulang kiriman. Perubahan kewenangan saat permintaan berlangsung mencegah konfirmasi lama tampil di sesi baru.
- **09 · Foto.** [Panel bukti](../../mobile/lib/features/proof/panel.dart) mengunci tombol selama penyimpanan, dialog dan pemeriksaan server. Bila arsip gagal, pengiriman langsung membutuhkan persetujuan pengguna, pemilik aktif yang sama dan jawaban kebijakan dari organisasi yang cocok dalam empat detik. Pembatalan atau jaringan gagal mempertahankan foto di pratinjau selama panel dan sesi tetap aktif. Pergantian akun saat pemeriksaan membatalkan penggunaan foto. Pemeriksaan kebijakan tidak membuktikan penerimaan transaksi. Tidak ada penghapusan arsip atau antrean.

## Bukti lokal

Lima kasus tambahan [R5](../../mobile/test/features/role_workflows_test.dart) gagal pada kode awal lalu lulus setelah perbaikan. Kasus mencakup izin ditolak atau hilang, waktu kejadian kosong, galat baca dan tulis, serta pencabutan akses ketika keputusan sedang dikirim. Tiga [uji penyimpanan](../../mobile/test/proof_performance_test.dart) menyimulasikan kegagalan tulis, pembatalan, jaringan terputus, pemeriksaan macet, respons lintas organisasi dan pergantian pemilik.

Jalankan dari direktori mobile.

```sh
flutter analyze --no-pub
flutter test --no-pub -r expanded test/proof_performance_test.dart test/features/role_workflows_test.dart
flutter test --no-pub --concurrency=3 -r expanded
```

Hasil aktual — 21/21 tes terfokus dan 315/315 tes Flutter lengkap lulus. Analisis Flutter bersih. Pemeriksaan format kelima berkas Dart tidak menghasilkan perubahan. Pemeriksaan selisih Git mobile bersih.

## Sisa pekerjaan

Tidak ditemukan kebutuhan perubahan kode tambahan untuk dua jalur kegagalan di atas dalam cakupan simulasi. Pemindaian QR Cleaning masih belum tersedia. Skenario R2 pada [matriks](test-matrix.md) menggunakan penugasan area, checklist dan bukti foto. Pengujian R2 tidak mencakup klaim keberhasilan pemindaian tersebut.

| Tiket | Verifikasi eksternal yang masih terbuka |
|---|---|
| [36](verification-36.md) | Jalankan ulang R1–R5 dengan kandidat yang memuat revisi ini. Cocokkan patroli dan serah terima Security, pemulihan foto per area Cleaning, order dan KM Driver saat berhenti, pengajuan tunggal Staff serta keputusan Supervisor lintas petugas. Uji pencabutan izin di server dan cocokkan log audit dengan hasil akhir setelah koneksi putus. |
| [09](verification-09.md) | Pada perangkat uji periksa ruang 499 MB, 149 MB dan kegagalan tulis nyata, keterbacaan watermark dua orientasi, pembatalan dan penerimaan unggahan langsung. Ukur P95 beranda, kamera dan kompresi, RAM, ukuran JPEG, unduhan dan baterai delapan jam sesuai Q23–24 dan Q69. |

Catat di [lembar perangkat](physical-checklist.md). Hasil lokal belum membuktikan kelulusan UAT atau kesiapan produksi. APK yang dibuat sebelum perubahan ini belum memuat perbaikan tersebut.
