# 73 · Portal agregat per layanan

Basis kerja lokal 86b6f0a. Verifikasi otomatis oleh agen portal. Belum disahkan oleh pemilik layanan. Tanpa migrasi tambahan untuk tiket 73.

## Perubahan

Sebelumnya halaman klien dan operator berbagi tampilan rincian personel. Total kehadiran terbuka dapat mencakup tanggal sebelum kontrak. Portal menampilkan indikator khusus layanan, mengosongkan tampilan ketika akses dicabut dan mempertahankan tautan khusus Driver. Panel pengaduan tetap memerlukan sakelar sendiri.

- [API](../../../app/client_portal/service.py) menguji keanggotaan, cakupan, perusahaan pilot, lokasi dan kepemilikan layanan. Dua pemilik bersamaan untuk lokasi dan layanan yang sama ditolak karena roster tidak menyimpan pemilik kontrak. Lokasi yang sama dengan layanan berbeda tetap dapat digunakan.
- [Perhitungan](../../../app/client_portal/aggregates.py) memakai roster berjalan dan target per pos. Kehadiran sebelum tanggal kontrak atau dari layanan lain tidak mengisi kebutuhan. Tanpa target, estimasi ditandai. Angka Manpower menghitung catatan hasil terverifikasi tanpa menjumlahkan satuan yang berbeda.
- [Portal klien](<../../../frontend/src/app/(portal)/client-portal/aggregate.tsx>) tidak memuat tombol foto, ekspor atau rincian pegawai. Tagihan belum tersedia untuk klien sampai hak Finance dan penerbitan dibuktikan. Tidak ada izin baru untuk ekspor umum.
- [Akses Driver](../../../app/driver/report_access.py) memakai sakelar dan daftar perusahaan pilot yang sama pada kontrak aktif dan masa penyelesaian. Alur khusus Driver tetap memerlukan kewenangan Driver.

## Verifikasi sintetis

PostGIS 16 sementara melalui scripts/test-isolated.sh. Enam uji awal test_client_portal dan test_release_features lulus. [Uji lintas klien](../../../tests/test_portal_aggregates.py) mencakup dua perusahaan di satu lokasi, penolakan lokasi di luar peran PIC, tanggal sebelum awal, hari setelah akhir, hari ke-31, hilangnya identitas dan hasil Manpower. Uji panel web memeriksa filter, tautan Driver dan data lama setelah respons 403. TypeScript dan ESLint direktori portal lulus.

## Batas rilis

Tiket 70 belum membuktikan seluruh profil, pendaftaran tanpa karyawan, permintaan perubahan dan pelimpahan PIC umum. Tiket 72 masih memerlukan pengingat, peninjauan penempatan dan seluruh alur penyelesaian administratif. Pemantauan langsung kontrak umum selalu tertutup setelah berakhir. Uji penerimaan klien dan verifikasi perangkat Driver masih diperlukan.

Pertahankan CLIENT_PORTAL_ENABLED tertutup di produksi. Uji daftar CLIENT_PORTAL_PILOT_IDS bersama PIC berwenang sebelum membuka layanan. Jika ada penyimpangan hentikan akses portal, muat ulang semua API dan perbarui sesi, pertahankan data dan periksa audit. Penutupan juga memengaruhi akses PIC Driver pada masa penyelesaian. Koordinasikan tindak lanjut lewat petugas internal.

## Tindak lanjut isolasi

Akses langsung ke [Billing](../../../app/billing/service.py) sebelumnya memeriksa lokasi dan persetujuan internal tanpa memastikan kepemilikan kontrak dan penerbitan. Akun klien tidak boleh mengambil daftar, detail atau CSV Billing internal meskipun lokasi cocok. Kasus uji memasang satu run sintetis disetujui, lalu memeriksa ketiga jalur dan akses admin. Uji waktu membandingkan Jakarta dan Jayapura pada satu waktu yang jatuh pada tanggal lokal berbeda.

Regresi [PIC Driver](../../../tests/test_driver_placements.py) mengalihkan daftar pilot ke perusahaan lain, memeriksa penolakan portal, laporan dan izin sesi, lalu memulihkan pilot dan menutup sakelar portal. Ekspor [laporan Driver](../../../tests/test_driver_reports.py) diperiksa dengan dua klien dan penyaringan bukti.

Enam regresi tambahan lulus dalam 192,05 detik dengan dua peringatan, mencakup siklus PIC Driver, ekspor Driver, sakelar, isolasi agregat dan rekap kontrak. Pemeriksaan akhir perubahan kalender dan penolakan Billing langsung termasuk dalam pengujian integrasi bersama.

Uji integrasi akhir lulus untuk dua kalender pada satu saat, penolakan akses langsung daftar, detail serta ekspor Billing oleh PIC, dan akses daftar oleh admin. PostgreSQL memakai parameter bertipe tanggal dan waktu dengan zona untuk pemilihan hari per lokasi.
