# Akses dan periode Laporan

Keputusan desain ini memperluas hak akses yang direncanakan dalam ADR 0003. Izin melihat dan mengekspor diperiksa terpisah agar perluasan akses tidak membuka data di luar tanggung jawab pengguna. Implementasi dan pengujian izin baru masih diperlukan.

## Cakupan akses

| Peran | Monitoring | Rekap | Tata kelola | Ekspor dengan izin tersendiri |
|---|---|---|---|---|
| Super Admin | Ya | Ya | Ya | Ya |
| HR Admin, Office Admin, Supervisor, Auditor, BUJP Admin | Ya | Ya | Tidak | Ya |
| Client Viewer | Ya | Ya | Tidak | Terbatas |
| Korlap | Ya | Ya | Tidak | Tidak |
| Squad Leader | Ya | Terbatas | Tidak | Tidak |
| Employee | Tidak | Tidak | Tidak | Tidak |

Backend membatasi setiap tampilan, detail dan ekspor menurut organisasi, lokasi, kontrak atau tim. Batas Rekap Squad Leader dan ekspor klien perlu diperinci sebelum diaktifkan.

Klien menerima agregat kontraknya secara default, meliputi kebutuhan, kehadiran, kekurangan, pengganti, SLA, patroli dan aktivitas layanan. Nama dan jam kerja aktual hanya tersedia bila kontrak mengizinkan. Alasan sakit, dokumen medis, nominal gaji dan lembur, foto biometrik, skor verifikasi dan riwayat disiplin internal dikecualikan.

## Kehadiran dan pemenuhan

- Gunakan jadwal aktual sebagai dasar kewajiban hadir, atau kalender kerja untuk pola reguler. Dari 20 shift wajib dengan 18 kehadiran, tingkat kehadiran 90%.
- Izin, sakit dan cuti yang disetujui mengurangi kewajiban individu. Sesuai ADR 0002, kebutuhan lokasi tetap. Bila 8 dari 10 hadir dan 2 berizin, kehadiran individu 100%, pemenuhan 80%, kekurangan 2 dan alpa 0. Dua pengganti sah menaikkan pemenuhan menjadi 100%.
- Sebelum shift dimulai, tampilkan “Belum waktunya”. Selama shift, gunakan “Belum check-in” untuk petugas tanpa catatan masuk. Tetapkan alpa hanya setelah shift dan toleransi organisasi berakhir, tanpa kehadiran sah, izin disetujui atau tinjauan yang belum selesai. Koreksi memerlukan persetujuan dan jejak audit.
- Tanggal bertugas mengikuti awal shift menurut waktu lokasi. Tampilkan tanggal dan waktu aktual saat masuk dan pulang.
- Bila target tidak tersedia, tandai pemenuhan berbasis jadwal sebagai perkiraan. Persentase tanpa dasar atau dengan penyebut nol ditampilkan sebagai “—”. Nol kehadiran dari target positif berarti 0%. Kegagalan memuat data menampilkan kesalahan dan pilihan mencoba kembali.

## Riwayat resmi

Setiap organisasi dapat menetapkan batas periode payroll sendiri, dengan bulan kalender sebagai bawaan. Periode terbuka mengikuti koreksi yang disetujui. Penguncian mempertahankan angka yang telah disahkan agar laporan klien dan payroll dapat ditelusuri. Koreksi berikutnya memerlukan pembukaan kembali dengan persetujuan atau revisi resmi yang menyimpan riwayat perubahan.
