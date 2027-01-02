# 69 dan 77 · Kontrak, amandemen dan pengaduan

Basis lokal 86b6f0a beserta perubahan Fase 7. Agen kontrak melakukan verifikasi sintetis. Pemilik proses belum meninjau perubahan. Rilis dan aktivasi tetap ditahan.

## 69 · Penggunaan dan batas kewenangan

Buka **Lokasi operasional → Kontrak** pada baris lokasi. Pilih tanggal acuan untuk melihat versi yang berlaku dan riwayat per perusahaan, kontrak serta layanan. Ketentuan pertama mencatat dasar sejak awal kontrak yang sudah terdaftar. Isi nomor induk yang sama untuk mengelompokkan layanan milik klien yang sama. Nomor ini bukan pemberian akses. Setiap lokasi dan layanan tetap memiliki ID kontrak tersendiri.

[API kontrak](../../../app/site_clients/terms.py) menyimpan kebutuhan minimum, kompetensi, jam layanan, pola sif, SLA, standar, PIC, ketentuan berbagi, alasan dan referensi dokumen. Isi referensi internal, jangan menyertakan berkas sensitif, kredensial atau tautan bertanda tangan. Catatan berbagi tidak mengaktifkan izin baru. Ketentuan komersial berupa nilai rupiah dan metode penagihan hanya tersedia bagi Super Admin, dengan peninjauan Super Admin lain. HR organisasi dapat mengelola ketentuan operasional tanpa membaca atau mengganti nilai terdahulu. Batas ini merupakan pilihan konservatif sambil menunggu pengesahan profil pada tiket 03.

Simpan draf lalu ajukan, atau ajukan langsung. Pembuat dapat menarik pengajuan. Peninjau lain menyetujui atau menolak dengan catatan. Hanya versi disetujui berlaku. Pengajuan kedua saat versi masih terbuka dan perubahan surut atas versi yang sudah berlaku ditolak. Penangguhan, pengaktifan kembali, penghentian dini, pembatalan sebelum mulai dan pengarsipan memerlukan keputusan independen pada tanggal lokal yang sama. Setelah hari berganti, tarik pengajuan status lalu ajukan ulang. Catatan audit tidak berisi nilai atau isi dokumen.

Alur pendaftaran kontrak lama tetap dipertahankan untuk kompatibilitas. Penambahan ketentuan tidak menonaktifkan kontrak yang sudah disahkan. Setelah riwayat dimulai, perubahan langsung melalui formulir lokasi dan konfigurasi pelanggan ditolak. Penggantian daftar kontrak memperbarui pasangan perusahaan, lokasi, layanan dan referensi yang sama tanpa menghapus ID lama. Kontrak tanpa versi yang dikeluarkan dari daftar dinonaktifkan. Rekonsiliasi dahulu referensi ganda yang belum dibedakan. Versi kebutuhan tidak mengubah jadwal terbit, penggajian atau tagihan secara otomatis.

## 77 · Pengaduan

[API pengaduan](../../../app/phase6/service_complaints.py) memakai ID kontrak tetap. Penulisan mengunci kontrak yang diperiksa agar tidak bersamaan dengan penangguhan. Pemeriksaan waktu lokal dilakukan pada saat yang sama dengan pemeriksaan lingkup portal. Klien hanya membaca proyeksi publik dalam kontrak aktif. Pembukaan kembali, catatan dan bukti internal mengikuti [verifikasi Fase 6](../fase-6/driver-pengaduan.md). Pengaktifan fitur, izin tulis klien dan hak penyelesaian setelah kontrak berakhir tidak diperluas. Tiket 70 dan 72 tetap memerlukan verifikasi tersendiri. Pengaduan Driver pada portal Driver tetap mengikuti mode serta kebijakannya sendiri.

## Bukti dan pemulihan

- Sebanyak 19 uji backend lulus dengan dua peringatan dalam 361,59 detik pada kelompok test_contract_terms, test_site_clients_api, test_client_portal dan test_release_features. Pengujian integrasi setelah penggabungan perubahan portal dicatat terpisah.
- [Regresi kontrak](../../../tests/test_contract_terms.py) lulus pada PostGIS 16 sekali pakai dengan scripts/test-isolated.sh. Tanggal sintetis 31 Maret, 1 April dan 15 April menghasilkan kebutuhan 20, 25 dan 28 pada ID yang sama. Kontrak mendatang terjadwal, hari terakhir aktif, hari sesudahnya berakhir. Pengajuan belum sah tidak mengganti hasil sebelumnya. Persetujuan sendiri, peninjauan komersial oleh HR dan pengaktifan lewat formulir lama ditolak.
- [Uji antarmuka](<../../../frontend/src/app/(portal)/offices/contract-terms.test.tsx>) memeriksa pemilihan tanggal dan pengiriman keputusan pada versi yang dituju. Delapan uji web lokasi, amandemen dan pengaduan lulus. Pemeriksaan TypeScript, ESLint berkas kontrak baru dan Ruff berkas baru serta pengaduan lulus.
- [Regresi pengaduan](../../../tests/test_service_complaints.py) mencakup penolakan setelah penangguhan atau akhir kontrak, kemudian pemulihan riwayat saat kontrak sintetis kembali berlaku.

Terapkan [migrasi 0125](../../../migrations/versions/0125_contract.py) setelah 0124 dan selaraskan hak peran. Jika hasil menyimpang, tahan pengajuan, verifikasi akses portal dan kembalikan versi aplikasi yang memahami perlindungan riwayat. Pertahankan kontrak, pengaduan dan jurnal. Migrasi menolak penurunan skema ketika riwayat telah terisi.

Verifikasi gabungan 77 lulus untuk penangguhan dan akhir kontrak. Dashboard dan API menolak akses pelanggan serta perubahan internal atas kontrak yang tidak aktif. Mengaktifkan kembali kontrak sintetis yang sama mempertahankan riwayat. Tidak ada pengecualian akses penyelesaian baru.
