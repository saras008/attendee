# Tiket 09 · Audit tindakan sensitif

31 Desember 2026 · Salinan kerja 0bab090 dengan perubahan lokal. Peninjau otomatis Codex. [Tiket](../issues/09-logs.md) · [Pencatatan](../../../app/services/audit_service.py) · [API audit](../../../app/api/v1/endpoints/audit.py) · [Regresi](../../../tests/test_audit.py)

## Kondisi dan perubahan

Permintaan ekspor lintas organisasi dapat ditolak sebelum fungsi audit ekspor berhasil dipanggil. Catatan hasil permintaan kini ditulis dengan transaksi terpisah setelah identitas sesi tervalidasi, termasuk ketika transaksi bisnis dibatalkan. Organisasi pada catatan hasil merupakan organisasi akun. Peristiwa bisnis spesifik mempertahankan organisasi sumber daya yang sah.

- Log teknis memuat pola rute, metode, status, durasi dan ID permintaan. Untuk permintaan berotorisasi, server membuat ID baru dan mengembalikannya di X-Request-ID. Tidak ada query string atau badan permintaan dalam ringkasan ini.
- Kategori keamanan mencakup akses akun, perangkat, faktor kedua, konfigurasi, persetujuan dan penolakan akses. Kategori bisnis mencakup perubahan karyawan, jabatan, penempatan, mutasi, persetujuan massal, laporan, ekspor dan bukti pada rute yang cocok. Pemisahan menggunakan kategori pada penyimpanan audit yang sama. Nilai sebelum dan sesudah berasal dari layanan domain.
- Detail audit menunjukkan kategori, hasil dan ID permintaan bila tersedia. API menerima parameter request_id dengan 32 digit heksadesimal. Super Admin atau auditor organisasi penuh dapat menelusuri log sesuai lingkup. Panel keamanan hanya menerima daftar kejadian terbatas.
- Redaksi rekursif mencakup kata sandi, kredensial, token, kode pemulihan, OTP, data biner, biometrik dan isi dokumen dengan nama bidang sensitif. Jangan menyisipkan rahasia ke teks alasan. Penyaringan nama bidang tidak menjamin pembersihan teks bebas.

## Pengujian dan batas

Uji ekspor lintas organisasi membuktikan 403, korelasi dengan rekaman keamanan dan ketiadaan isi dokumen, header login, parameter asing serta ID buatan klien. [Uji retensi Driver](../../../tests/test_driver_retention.py) memeriksa bukti kedaluwarsa, penahanan saat SOS terbuka, pelepasan setelah penyelesaian, versi usang, penolakan akses dan 404 setelah penghapusan. Ini belum mencakup semua bentuk penahanan resmi lintas modul. [Tiket 10](../issues/10-privacy.md) tetap memerlukan keputusan manusia. ADR 0025 dan aturan pemrosesan foto tidak diubah.

Tidak ada migrasi khusus audit. Metadata memakai kolom JSON yang sudah ada. Jika transaksi audit tambahan gagal, logger security.audit mencatat kegagalan tanpa mengulang mutasi yang sudah selesai. Belum ada jaminan pengiriman ulang ke penyimpanan independen. Pantau kegagalan, hentikan alur terdampak dan cocokkan catatan domain dengan log teknis sebelum mengaktifkan kembali. Kegagalan sebelum identitas tervalidasi hanya tersedia pada log teknis. UAT dan persetujuan rilis masih terbuka.

[Hasil dan cara mengulang regresi gabungan](persetujuan.md)
