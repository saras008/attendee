# Konfirmasi penerimaan transaksi kritis setelah bukti dapat dipulihkan

Target pemulihan database 15 menit masih memungkinkan hilangnya transaksi yang baru dikonfirmasi. Sebelum menyatakan transaksi kritis diterima, server harus memastikan bukti dan informasi untuk mencocokkan transaksi dapat dipulihkan secara independen dari database yang dikembalikan ke waktu sebelumnya. Salinan pada HP membantu pemeriksaan ketika tersedia, tetapi perangkat dapat hilang atau rusak.

Gunakan ID transaksi yang stabil saat pengiriman ulang dan pertahankan nomor bukti sesuai [ADR 0025](0025-watermark-foto-operasional.md). Cocokkan organisasi, petugas, penugasan, jenis dan isi transaksi sebelum mengembalikan hasil sebelumnya. Pisahkan konflik untuk ditinjau. Penerimaan tidak mengesahkan kehadiran.

Uji rekonsiliasi sebelum beralih sesuai [ADR 0028](0028-pemulihan-database.md). Pertahankan batas akses dan retensi sumber. Pilihan penyimpanan masih perlu diuji, termasuk tambahan waktu respons. Bila ketahanan belum terbukti, tahan peluncuran dan perketat pemulihan.
