# Driver dan pengaduan lintas layanan

31 Desember 2026 · Basis lokal 86b6f0a beserta perubahan Fase 6. Verifikasi otomatis oleh agen Driver. Peninjauan pemilik proses masih terbuka. Semua aktivasi ditahan.

## Bukti lokal

Data sintetis dalam PostgreSQL/PostGIS 16 sekali pakai melalui scripts/test-isolated.sh. Total 27 uji backend lulus dalam beberapa kelompok. Satu alamat sintetis semula gagal validasi saat penyiapan. Setelah alamat diperbaiki, skenario yang sama lulus.

- **54** · Tiga uji terarah pada test_driver_placements dan test_driver_reviews. Pengawas Cleaning tidak memperoleh data Driver. Akses pengawas kontrak sebelum penempatan pertama dan siklus klien tetap berjalan.
- **65** · Lima [regresi outsourcing](../../../tests/test_driver_outsourcing.py) dan satu [simulasi posisi](../../../tests/test_driver_positions.py). Kebutuhan 10, terisi 9, kosong 1, sakit 1 dan hadir 8. Kehadiran dengan kontrak berbeda tidak dihitung. Ringkasan per kontrak tidak memuat perjalanan. Transaksi lama terbuka lalu SIM tidak valid menahan peralihan. Setelah koreksi, hanya organisasi uji berubah. Akhir kontrak melepas penempatan tanpa memberhentikan sembilan karyawan.
- **66 dan 74** · 17 regresi pada test_driver_mobile, test_driver_release, test_driver_offline, test_driver_reports dan test_backup_requires_same_client_even_at_shared_office. Regresi outsourcing juga memeriksa standby dan aktivitas tanpa penghitungan ganda, pengingat serta cutoff PIC.
- **77** · Satu [siklus pengaduan](../../../tests/test_service_complaints.py) dari pencatatan, penanganan, pengajuan bukti berbentuk referensi internal, verifikasi oleh orang berbeda hingga pembukaan kembali. Revisi usang ditolak. Klien berbeda di lokasi sama tidak dapat membaca aduan. Portal hanya membaca status, tanggapan publik dan kronologi tersaring. Catatan, bukti dan pelaku internal tetap tersembunyi. Sakelar nonaktif menutup akses.

Di frontend jalankan npm test untuk src/app/(portal)/driver dan src/components/dashboard/service-complaints.test.tsx. Sebanyak 18 uji Driver dan satu uji pergantian filter saat permintaan tertunda serta kegagalan sumber aduan lulus. TypeScript dan ESLint berkas komponen serta tes terkait lulus. Di mobile, flutter test --no-pub test/features/driver meluluskan 13 uji. Tidak ada perangkat terhubung lewat adb.

## Pemeriksaan sebelum aktivasi

Ikuti [panduan rollout](../../../docs/driver-rollout.md). Bukti lokal belum mengesahkan tiket 74.

1. P0 penempatan masih membutuhkan simulasi mutasi massal dengan identitas tetap, batas kapasitas dan orang unik lintas cabang.
2. P0 hari kerja membutuhkan perangkat fisik untuk luring, GPS, biometrik, SOS dan pencabutan akun. Uji kelelahan lintas hari, bukti sakit menyusul serta SIM di seluruh jalur sebelum menutup 66.
3. P0 portal dan rekap menunggu 68 dan 73. Verifikasi kunci periode, koreksi resmi, audit setelah ekspor, isolasi PIC lintas kontrak dan batas masa penyelesaian.
4. Tiket 77 hanya untuk kontrak aktif yang pemiliknya jelas. Tahan perluasan sampai 69 memvalidasi perubahan kontrak. Uji ulang hak setelah akhir kontrak bersama 73. Migrasi 0122 tidak mengaktifkan fitur. Portal tidak membuka hak tulis klien.

Jika hasil menyimpang, hentikan perluasan, nonaktifkan client_complaints, pertahankan riwayat dan jangan turunkan migrasi berisi data. Untuk Driver gunakan prosedur pemulihan yang telah diuji pada salinan terisolasi sebelum peralihan. Jangan membalik mode organisasi secara langsung.
