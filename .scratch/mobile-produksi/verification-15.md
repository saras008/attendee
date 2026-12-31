# Aktivitas sesuai penugasan

31 Desember 2026 · mobile 26d28ea dengan perubahan lokal · Codex aktivitas15 · berjalan. [Navigasi 06](verification-06.md) dan [lima peran 36](verification-36.md) masih membutuhkan pemeriksaan lapangan.

## Perilaku

- Security melihat jumlah titik dipindai dan dilewatkan, titik berikutnya dan batas waktu rute menurut jam perangkat. Rute selesai tidak menawarkan titik berikutnya. Patroli, Buku tamu, SOS dan laporan insiden mengikuti pengaturan.
- Cleaning melihat progres area dan instruksi, dengan prioritas untuk pekerjaan yang harus diulang. Checklist, laporan dan temuan tetap melalui alur operasional yang ada.
- Driver melihat perjalanan aktif lalu order berikutnya. Mode outsourcing mengarahkan ke roster. Isi detail saat kendaraan berhenti aman. Aplikasi tidak mendeteksi gerakan kendaraan.
- Staff mendapat pintasan ke tab absensi, jadwal, riwayat, cuti dan izin termasuk saldo, pengumuman, profil dan bantuan. Koreksi mengikuti pengaturan.
- Bagian Tim Saya memisahkan tinjauan dan tujuan tim sesuai izin. Untuk Cleaning tampil kehadiran, inspeksi dan temuan. Untuk Security tampil kehadiran, petugas unik yang menunggu verifikasi absensi dan insiden berdasarkan penugasan patroli. Baris pending_review tanpa ID petugas tidak dihitung. Ringkasan mengandalkan GET server dan dapat dimuat ulang. Identitas akun, organisasi, peran dan lokasi dalam snapshot izin menentukan sumber data baru. Tidak ada pemberian akses oleh klien, perubahan API atau migrasi.

## Pengulangan lokal

Dari mobile, Flutter dengan fixture sintetis dan provider tiruan pada tes navigasi.

```sh
flutter test --no-pub -r expanded test/features/home/{activity_summary,app_shell}_test.dart
flutter analyze --no-pub lib/app/shell/work_tabs.dart lib/features/home/data/activity_summary.dart test/features/home/{activity_summary,app_shell}_test.dart
```

Tahap pertama lulus 17/17 termasuk 14 skenario aplikasi dan tiga tes ringkasan. Setelah penambahan indikator pending_review, pengulangan khusus ringkasan lulus 4/4, total 18 kasus berbeda. Analisis empat berkas dan pengulangan dua berkas ringkasan bersih. Skenario tambahan mencakup dua shift petugas sama, perubahan lokasi, pencabutan hak tim, penonaktifan patroli, pengulangan titik, batas akhir rute, pengerjaan ulang dan mode outsourcing.

## Batas penerimaan

Ulangi R1–R5 di staging saat lokasi dan peran berubah, termasuk penolakan server atas akses lama. Uji layar sempit, koneksi putus dan pemuatan ulang sesudah perubahan tugas. Konfirmasi kebutuhan petugas, izin, jumlah persetujuan dan pengganti lintas layanan dengan pemilik kontrak API sebelum menganggap Q44 lengkap. Jumlah petugas yang dijadwalkan bukan target kebutuhan. Uji serah terima dan bukti di perangkat sesuai [lembar fisik](physical-checklist.md). Bila ada regresi, tahan distribusi dan pulihkan kandidat kompatibel tanpa menghapus antrean.
