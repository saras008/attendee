# Verifikasi lintas fase · Driver dan prasyarat operasional

Basis lokal 86b6f0a dengan perubahan kerja. Verifikasi sintetis oleh agen integrasi. Pengesahan pemilik proses masih terbuka. Tidak ada aktivasi, pengiriman eksternal atau penggunaan data pengguna nyata.

## 74 · Batas pengalihan

[Pratinjau dan aktivasi](../../../app/driver/outsourcing.py) menggunakan daftar organisasi pilot yang sama. Di produksi daftar kosong menolak pengalihan baru. Daftar ini mencatat keputusan operator dan tidak membuktikan kelulusan uji dengan sendirinya. Super Admin tetap harus melewati pemeriksaan data. [Panduan pemulihan dan batas daftar](../../../docs/driver-rollout.md) berlaku pada kedua server.

1. **Penempatan**. [Regresi posisi](../../../tests/test_driver_positions.py) memeriksa pratinjau 50 orang Manpower, penolakan batch berisi karyawan organisasi kontrol, mutasi dengan ID dan nomor tetap, serta 11 keterisian cabang oleh 9 orang unik. Kelebihan kapasitas, transaksi lama, SIM kedaluwarsa dan organisasi di luar daftar memblokir pemeriksaan terkait. Tidak ada mutasi di luar data uji.
2. **Hari kerja dan 66**. [Alur mobile](../../../tests/test_driver_mobile.py) dan [sinkronisasi](../../../tests/test_driver_offline.py) mencakup sesi lintas malam, bukti ganda, SOS dan pencabutan izin. Verifikasi di perangkat fisik tetap diperlukan untuk GPS, biometrik, kamera, kehilangan koneksi, penerimaan SOS dan pencabutan sesi. Periksa juga kelelahan beberapa hari berturut-turut, sakit dengan bukti menyusul, eskalasi absensi, SIM di seluruh jalur dan keputusan HR saat PIC belum merespons pada cutoff.
3. **Portal dan rekap**. [Periode](periode-68.md) mengunci sumber payroll dan billing secara terpisah. [Rekap Driver](../../../app/driver/files.py) mencatat ID dokumen pengganti pada audit dokumen asal dan ID asal pada koreksi. Riwayat tidak ditimpa. Validasi dengan [regresi rekap](../../../tests/test_driver_outsourcing.py) dan [koreksi](../../../tests/test_driver_reviews.py). Pemeriksaan ekspor bersifat sintetis. Uji ulang autentikasi tambahan, periode penyelesaian, pembuatan otomatis dan persetujuan lintas peran di staging.

## Prasyarat lain

- **58**. [Retensi](../fase-1/retensi.md) masih draf. Verifikasi kedaluwarsa memakai parameter sintetis. Tanpa keputusan pemilik proses, privasi dan hukum, tidak ada pemberlakuan durasi atau penghapusan fisik.
- **60**. [Regresi SOS](../../../tests/test_security_ops.py) memakai antrean lokal. Ukur dari tombol perangkat sampai tampil di dashboard aktif lewat jaringan staging saat kanal utama terhambat. Target lima detik belum terbukti di lapangan. Jangan putus kanal darurat saat pemulihan.
- **64**. [Skenario QR](../fase-6/cleaning-61-64.md) memerlukan dua perangkat, area berbeda, penolakan kamera, rotasi kode, foto pengecualian dan kirim ulang ketika hari berganti. Flutter hanya mendeteksi macOS dan Chrome. Sebanyak 25 tes Flutter pada direktori Driver dan Cleaning lulus. Kode mobile berada di repositori terpisah.

## Instalasi dan pemulihan

PostgreSQL/PostGIS 16 sementara di tmpfs, migrasi ke 0125_contract, turun ke 0123_site_performance lalu naik kembali. Daftar tabel aktual sama dengan metadata ORM dan daftar hak database. Tidak ada uji downgrade pada data produksi. API hanya mendapat SELECT, INSERT dan UPDATE pada report_periods serta contract_terms. Worker tidak mendapat akses. Sebanyak 15 uji konfigurasi Compose lulus.

Sebelum rilis, uji cadangan dan pemulihan pada salinan staging, terapkan migrasi dan hak peran, samakan versi API dan web serta daftar pilot pada dua server. Bila ada penyimpangan tahan aktivasi baru, tutup fitur terkait, pertahankan kunci periode, jurnal dan bukti. Pulihkan versi kompatibel. Jangan menurunkan skema berisi riwayat.

## Hasil integrasi lokal

- Sebanyak 17 uji posisi, outsourcing, aktivasi dan registrasi Driver lulus. Sebanyak 20 uji API prasyarat mencakup Security, Cleaning, Driver luring, hari kerja mobile dan retensi.
- Empat uji lanjutan lulus untuk rotasi penerima SOS, batas durasi 720 menit melewati tengah malam, jejak koreksi setelah ekspor dan pencabutan pengaduan. Peringatan durasi per tugas hanya muncul sekali. Skenario ini tidak mengukur akumulasi kelelahan beberapa hari.
- Empat regresi integrasi lulus setelah perbaikan kalender lintas zona dan pemilihan pemeriksa. Dua lokasi pada satu saat mengikuti hari lokal Jakarta dan Jayapura. Pengguna portal ditolak pada daftar, detail dan ekspor billing internal. Pada mode lama, supervisor lokasi di luar layanan mendapat daftar Driver kosong dan tidak lagi menggeser manajer yang berhak. Penugasan supervisor Driver yang sah tetap diutamakan.
- TypeScript serta 46 uji web pada 15 berkas lulus. Kelompok pengujian di dokumen terkait sebagian tumpang tindih dan tidak boleh dijumlahkan sebagai total uji unik.

Putaran gabungan terakhir pada salinan kode yang sama lulus 13 tes backend dengan dua peringatan dalam 52,73 detik. Cakupan meliputi seluruh test_driver_reviews, alur outsourcing, test_portal_aggregates, test_service_complaints, test_period_closing, test_contract_terms, rotasi SOS dan peringatan lintas malam.
