# Strategi pengujian dan UAT

## Batas aman

Gunakan [runner database sekali pakai dan pemeriksaan staging](../../docs/dashboard-staging.md) untuk uji backend.

Gunakan organisasi, nama, perangkat dan berkas sintetis. Pisahkan sedikitnya dua organisasi, dua lokasi per organisasi dan dua klien pada satu lokasi. Uji dengan zona waktu berbeda. Jangan gunakan data pengguna asli. Sebelum pytest, verifikasi secara lokal bahwa DATABASE_URL menunjuk database uji sekali pakai khusus. Jangan cetak rahasia. Fixture backend menghapus dan membuat ulang tabel. Hentikan bila target meragukan atau pembersihan gagal. Jangan gunakan database dev, staging bersama atau produksi untuk fixture itu.

## Urutan dan bukti

1. Unit. Uji rumus, waktu, status dan aturan domain. Catat masukan serta keluaran eksak.
2. Integrasi. Gunakan migrasi dari versi sebelumnya dan instalasi kosong. Uji API dengan peran benar, tindakan terlarang, lokasi berbeda, perubahan peran dan dua organisasi. Cocokkan perubahan tersimpan serta audit.
3. Web dan mobile. Uji BFF, API mobile, keyboard, pembaca layar, desktop, tablet dan mobile. Putuskan koneksi di tengah pengiriman. Kirim ulang dengan identitas sama dan buktikan hanya satu transaksi. Uji permintaan bersamaan dengan revisi lama.
4. Regresi. Jalankan skenario [per tiket](acceptance-criteria.md), temuan [audit lama](feature-audit.md) dan jalur hilir. Pratinjau yang dimatikan harus tetap tidak dapat digunakan melalui URL langsung.
5. Operasi. Latih kegagalan penyimpanan, database, Redis, worker dan kanal SOS terpisah dari produksi. Bandingkan jumlah, versi, jejak audit serta bukti sebelum dan setelah pemulihan. Catat durasi tiap tahap.
6. Simpan identitas versi, migrasi, lingkungan, profil peran, langkah, keluaran yang diharapkan dan aktual, artefak tersamarkan, waktu, penanggung jawab serta hasil uji ulang pada tiket.

## UAT per peran

| Pemeriksa | Skenario dan hasil yang harus terlihat |
|---|---|
| Super Admin | Periksa organisasi, audit dan pemulihan. Simulasi gagal harus mempertahankan database aktif. |
| HR Admin | Mutasi efektif 1 April mempertahankan data Maret. Berhenti bekerja memutus sesi meski pengalihan tugas tertunda. |
| Office Admin | Buka hanya lokasi sendiri. Filter dan ekspor tidak melampaui izin. |
| Supervisor | Susun jadwal, periksa cuti, lengkapi jam pulang kosong dengan bukti. Perubahan jam lama diarahkan ke HR. |
| Danru | Ganti petugas di tengah patroli. Pertahankan hasil pindai dan catat jeda pos. |
| Supervisor Cleaning | Dua anggota menyelesaikan paket malam yang sama. Item kritis gagal memicu inspeksi ulang. |
| Supervisor Driver | Uji data sintetis, batas satu klien, standby, SIM dan keputusan lembur independen. |
| Finance | Bandingkan BKO pengganti dengan tagihan. Kompensasi sah tidak menambah tagihan otomatis. |
| Direktur | Telusuri KPI agregat sampai batas kewenangan. Periksa penandaan data kurang lengkap. |
| Employee | Check-in sebelum tengah malam, check-out besok, kirim ulang luring dan klarifikasi catatan sendiri. |
| PIC Klien | Buka kontrak yang aktif. Setelah berakhir hanya akses penyelesaian yang sah, tanpa bukti langsung. |

Setiap pemeriksa mencatat hasil normal, satu kegagalan dan satu penolakan akses. Bila modul dikecualikan, catat dasar dan bukti modul tidak aktif. UAT ditandatangani pemilik proses per lingkup.

## Beban dan pemulihan

Gunakan [probe baca](../../docs/PERFORMANCE_TESTING.md) sebagai pembanding awal. Tambahkan penulisan, foto, luring dan ekspor melalui [105](issues/105-load.md). Target penuh mencakup 10.000 karyawan, 500 lokasi, 100 klien, 200 sesi dashboard, 100 sesi portal, 1.000 transaksi absensi per lima menit, lonjakan 2.000, 500 perangkat sinkronisasi, impor 5.000 baris dan rekap 10.000 orang. Ukur kondisi normal, puncak, lonjakan dan beban panjang secara terpisah. Catat jaringan, perangkat, volume, durasi, p50/p95/p99, tingkat galat, jumlah transaksi unik serta antrean tersisa. Bandingkan dengan Q184–Q185 sesuai skala rilis. Jangan melaporkan hasil tahap kecil sebagai kapasitas penuh.

Ikuti [runbook](../../docs/BACKUP_RESTORE_RUNBOOK.md) dan ADR 0028. Ukur RPO dari selisih waktu transaksi terakhir yang dipulihkan terhadap titik gangguan. Ukur RTO sejak gangguan sampai fungsi bisnis terverifikasi. Bandingkan setiap kelas dengan Q189. Cocokkan metadata bukti dengan objek aktual dan uji pemulihan salinan terpisah.
