# Fase 6 · Layanan dan kinerja lokasi

Basis 86b6f0a dengan perubahan lokal. Data sintetis, tanpa pengiriman eksternal. Verifikasi oleh agen integrasi, peninjauan pemilik proses dan aktivasi produksi masih terbuka.

## 54 · Batas layanan

Sebelumnya sebagian akses patroli dan pemantauan Driver hanya mengandalkan lingkup lokasi. [Pemeriksaan server](../../../app/phase6/service_access.py) memadukan peran, penempatan, organisasi, lokasi, status perusahaan, periode kontrak berdasarkan zona lokasi dan pengaktifan Driver. Kartu tanpa ringkasan menampilkan ketidaktersediaan data. SOS bersama tetap tersedia untuk penanganan darurat.

[Uji API](../../../tests/test_service_access.py) memasang dua layanan pada satu lokasi. Supervisor Cleaning tidak memperoleh Security. Kontrak berakhir menghapus kartu. [Uji panel](<../../../frontend/src/app/(portal)/dashboard/service-panel.test.tsx>) memeriksa sumber gagal dan respons lama setelah pergantian lokasi. Regresi mencakup kasus, notifikasi, ringkasan sif dan isolasi dashboard.

## 75 dan 76 · Hasil kerja dan penilaian

[API](../../../app/phase6/site_performance.py) dan [panel](<../../../frontend/src/app/(portal)/dashboard/performance-panel.tsx>) mengelola target individu atau tim, satuan, kondisi, kendala dan riwayat. [Regresi](../../../tests/test_site_performance.py) menolak target nol, anggota asing, verifikasi sendiri dan revisi usang. Dari target 1.000, laporan 950 dikurangi 10 yang ditolak menghasilkan 940 diterima atau 94%. Koreksi mengosongkan hasil sampai diverifikasi kembali.

Pengelola memasukkan enam indikator secara manual dengan referensi sumber. Tidak ada impor otomatis atau sanksi individu. Bobot berjumlah 100, berlaku per tanggal dan tersimpan bersama hasil. Indikator berbobot tanpa data menghasilkan nilai kosong. Periksa periode kontrak untuk tanggal penilaian dan validasi sumber dengan pemilik lokasi sebelum menggunakan skor.

## Verifikasi dan pemulihan

Jalankan scripts/test-isolated.sh dengan berkas uji di atas pada PostGIS 16 sekali pakai. Uji web lokal mencakup dashboard, laporan, izin, pengaduan, patroli dan Cleaning. TypeScript dan 77 uji web lulus. Pada basis kosong, Alembic naik ke 0123_site_performance, turun ke 0119_operations_digest lalu naik kembali. Daftar tabel sesuai metadata dan daftar peran database. Ini belum menguji migrasi data produksi.

Sebelum rilis, uji pemulihan cadangan staging, terapkan migrasi 0120–0123 dan hak peran, lalu selaraskan versi API, worker dan web. Bila hasil menyimpang, tahan penulisan dan tampilan baru, pertahankan jalur SOS, pulihkan versi kompatibel dan rekonsiliasi riwayat. Jangan turunkan skema yang telah memuat riwayat.

Lihat [Security](security-55-60.md) dan [Cleaning](cleaning-61-64.md) serta [Driver dan pengaduan](driver-pengaduan.md) untuk batas uji masing-masing.

Regresi gabungan terakhir lulus 38 pengujian dengan 7 peringatan dalam 198 detik. Cakupan mencakup test_reports_api, test_service_access, test_site_performance, test_operations_cases, test_operations_notify, test_shift_digest, test_cleaning_services, test_driver_positions, test_service_complaints, test_security_ops, test_dashboard_isolation dan test_phase6_dashboard_reports_active_services_in_scope. Pemeriksaan QR menerima arahan no-store bersama private. Dua uji kinerja juga lulus terpisah setelah penambahan validasi tanggal kontrak.
