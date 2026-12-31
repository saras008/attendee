# Tiket 36 · regresi tugas inti lima peran

31 Desember 2026 · mobile 26d28ea dengan perubahan lokal · Codex peran36. Flutter lokal, data sintetis dan repositori tiruan, tanpa kontak dengan API produksi atau perangkat. Status berjalan. [Prasyarat 31](verification-31.md) dan [07](verification-07.md) masih menunggu verifikasi menyeluruh.

## Hasil

Dari direktori mobile dengan Bash atau Zsh, dua kelompok pengujian lulus masing-masing 70/70 dan 13/13. Analisis terfokus pada empat berkas bersih.

```sh
flutter test --no-pub --concurrency=2 -r expanded test/features/{home,patrol,visitors,emergency,driver,cleaning,roster,field_repositories_test.dart} test/core/sync/operation_sync*test.dart
flutter test --no-pub -r expanded test/features/{role_workflows_test.dart,leave}
flutter analyze --no-pub lib/features/attendance/presentation/attendance_review_screen.dart lib/features/leave/{data/leave_providers,presentation/leave_screen}.dart test/features/role_workflows_test.dart
```

Tujuh [tes baru](../../mobile/test/features/role_workflows_test.dart) mencakup R4 dan R5. Tiga masalah muncul sebelum perbaikan. Dialog konfirmasi masih memperlihatkan nama bawahan setelah pencabutan hak, dua ketukan dapat mengirim keputusan dua kali dan pengajuan darurat tanpa penanda submitted_by_me masih bisa diputuskan. Aplikasi kini menutup akses ke isi dialog saat kewenangan berubah, memuat ulang data sesuai kewenangan, mencegah pengiriman ganda saat permintaan berjalan dan hanya menawarkan keputusan darurat ketika server menegaskan petugas lain yang mengajukan. Server tetap menentukan otorisasi.

| Skenario | Cakupan lokal | Verifikasi tersisa di staging terisolasi |
|---|---|---|
| R1 Security | Progres pos, penggantian petugas, tamu aktif, konfirmasi serah terima, kegagalan sinkronisasi patroli dan SOS | Pindai QR penugasan, laporkan kegagalan, pastikan pulang tertahan sebelum serah terima wajib dan diizinkan sesudahnya. |
| R2 Cleaning | Draf per penugasan, checklist, pemisahan foto sebelum dan sesudah, inspeksi ulang, kegagalan patroli tidak menghambat sinkronisasi Cleaning | Putus jaringan setelah foto, buka ulang, pulihkan jaringan dan cocokkan satu bukti di area yang benar hingga inspeksi. |
| R3 Driver | Order terpilih, penolakan disertai alasan, pencegahan tindakan ganda, pemulihan antrean untuk pengguna terikat dan mode outsourcing | Kendaraan berhenti. Cocokkan KM dan bukti pada order yang sah untuk mode perjalanan. Pada mode outsourcing verifikasi tugas tanpa bukti perjalanan. |
| R4 Staff | Jadwal berubah, ketukan beruntun pada kirim cuti menghasilkan satu permintaan, status milik sendiri tanpa daftar tim | Periksa satu pengajuan di server dan status setelah masuk kembali. |
| R5 Supervisor | Cuti Saya dan Pengajuan Tim terpisah, penerusan pengajuan bawahan, pencabutan hak saat dialog terbuka, data tinjauan lama ditutup, pengajuan darurat sendiri atau pengaju tak diketahui diblokir | Uji dengan dua petugas, tim di luar lingkup dan pencabutan hak di server. Cocokkan keputusan serta jejak audit. |

Catat ID sintetis, penugasan, waktu dan status di [lembar perangkat](physical-checklist.md). Gunakan akun non-admin. Konfirmasi penolakan server secara terpisah karena pengujian widget tidak membuktikan izin backend. Jangan memulai pilot jika alur wajib gagal. Tidak ada perubahan API atau migrasi. Bila regresi terjadi, tahan distribusi dan gunakan kandidat kompatibel sebelumnya tanpa menghapus antrean.
