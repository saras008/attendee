# Security · tiket 55 sampai 60

Basis 86b6f0a dan perubahan lokal Fase 6, migrasi 0120. Verifikasi otomatis oleh agen Security. Peninjauan operasional dan aktivasi masih terbuka. Tidak ada pengiriman eksternal atau data nyata.

## Hasil lokal

Jalankan scripts/test-isolated.sh pada PostgreSQL/PostGIS 16 sekali pakai dengan [test_security_ops.py](../../../tests/test_security_ops.py), test_guard_routes.py, test_guard_notifications.py dan test_roster_api.py::test_handover_requires_incoming_acceptance_and_shows_active_visitors. Sebanyak 23 uji lulus. Empat uji terkait tamu dan operasi Security diulang dan lulus setelah penambahan skenario kedaluwarsa dan eskalasi serah terima. Uji ulang merupakan bagian dari 23 uji tersebut.

Di frontend, npm test untuk src/app/(portal)/patrol meluluskan 16 uji pada tiga berkas. [Regresi halaman](../../../frontend/src/app/(portal)/patrol/security/page.test.tsx) mencakup perubahan lokasi selama respons tertunda, kanal gagal dan waktu kemunculan SOS. Halaman /patrol/security memakai layanan dan kontrak aktif dari tiket 54. Server memeriksa kewenangan lokasi. Akses karyawan biasa ke jurnal dan pos ditolak.

- **55** · Kehadiran di lokasi tanpa konfirmasi pemimpin menyisakan satu kekurangan. Konfirmasi sah menutupnya. Konfirmasi ganda serta perubahan versi lama ditolak. Metode tersedia berupa kehadiran atau konfirmasi pemimpin.
- **56** · Regresi penugasan bertabrakan, pergantian penjaga, pemindai awal, pengiriman ulang lintas malam dan finalisasi. Putaran baru membekukan aturan bukti titik tanpa menyalin kredensial. Alasan teknis memerlukan catatan.
- **57** · Buku mutasi menyimpan versi dan inventaris. Serah terima memakai persetujuan penerima pada roster. Simulasi tugas wajib tanpa penerima belum memberi alarm lima menit sebelum akhir dan memberi satu alarm setelah akhir meski pekerja diulang.
- **58** · Kartu aktif tidak dapat dipakai ulang, daftar darurat kosong setelah keluar. Kebijakan sintetis visitor_retention satu hari untuk satu lokasi menyembunyikan data dua hari sebelumnya pada daftar, pencarian riwayat, keluar dan pengiriman ulang. Tidak ada masa simpan bawaan, aktivasi atau penghapusan fisik. Tunggu persetujuan dan penerapan kebijakan per lokasi pada tiket 10.
- **59** · Revisi laporan mempertahankan versi dan mengulang persetujuan independen. Riwayat dan catatan investigasi hanya tersedia pada API internal. Tidak ada jalur publikasi baru ke portal.
- **60** · Simulasi push terhambat, eskalasi sekali setelah lima menit dan penyelesaian beralasan teruji. Halaman aktif mengambil ulang setiap tiga detik dan menampilkan SOS dalam kurang dari lima detik dengan API tiruan. Uji ini tidak menjamin latensi jaringan, tab latar, perangkat fisik atau beban produksi.

## Batas aktivasi dan pemulihan

Validasi SOP pos, kewenangan, retensi, penerimaan inventaris, pengiriman pada perangkat uji dan waktu respons ujung ke ujung sebelum memperluas akses. Jika menyimpang, tahan aktivasi halaman dan pekerjaan eskalasi baru, jaga kanal darurat yang sudah berjalan, rekonsiliasi interval dan periksa kembali jurnal. Jangan menurunkan skema berisi riwayat.
