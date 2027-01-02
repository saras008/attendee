# 67 · Sumber historis rekap dan filter

Basis lokal 86b6f0a dengan perubahan kerja. Tiket 67 dari Fase 8 didahulukan karena menjadi prasyarat 68. Verifikasi sintetis oleh agen rekap. Persetujuan pemilik proses dan rilis masih terbuka.

## Temuan dan perbaikan

- [Uji mutasi](../../../tests/test_historical_recap.py) sebelumnya menghasilkan nol kewajiban di lokasi lama, padahal ada dua. Penyebabnya adalah penyaringan status dan lokasi karyawan saat ini sebelum membaca jadwal. [Layanan rekap](../../../app/phase6/services.py) tetap memeriksa hak pengguna saat permintaan dilakukan. Cakupan lokasi kewajiban mengikuti tanggal tugas. Akses petugas yang memerlukan hubungan tim atau lokasi saat ini tetap dibatasi.
- [Riwayat penempatan](../../../app/phase6/report_history.py) memakai mutasi yang telah diterapkan, lokasi utama, tanggal masuk, tanggal efektif keluar dan zona waktu. Jadwal tetap yang dimasukkan untuk periode lampau dapat memakai lokasi awal atau impor pertama. Untuk data lama tanpa riwayat, lokasi utama menjadi cadangan. Mutasi yang baru dijadwalkan tidak memindahkan kewajiban historis.
- [Sumber jadwal](../../../app/phase6/summary_roster.py) mendahulukan roster nyata lalu sel terbit, pola sif dan kalender tetap. Sif terbit menggunakan lokasi sif. Hari libur terbit tanpa ID sif diperiksa pada lokasi historis sehingga tidak berubah menjadi alpa setelah mutasi.
- [Rekap personel](../../../app/phase6/report_detail.py) menunjukkan jumlah penugasan hadir, hari hadir unik dan menit kerja. Menit bertumpang tindih tidak dihitung sebelum rekonsiliasi. [Web](<../../../frontend/src/app/(portal)/reports/personal-views.tsx>) serta [Excel](../../../app/phase6/report_excel.py) menggunakan hasil yang sama. Layanan catatan mengikuti layanan saat masuk jika tersedia.

## Verifikasi

PostGIS 16 sementara melalui scripts/test-isolated.sh. Sebanyak 12 uji backend lulus untuk test_historical_recap, [test_reports_api](../../../tests/test_reports_api.py) serta [test_period_closing](../../../tests/test_period_closing.py). Dua sif hari yang sama menghasilkan satu orang, satu hari dan dua penugasan. Skenario mutasi menghasilkan dua kewajiban di lokasi lama, satu di lokasi baru dan tiga pada tingkat organisasi. Hari sejak tanggal keluar tidak menambah kewajiban kalender tetap. Penggunaan ulang parameter laporan lintas organisasi ditolak. Dua uji terarah juga lulus untuk mutasi dengan sif terbit serta [pencabutan lingkup setelah pekerjaan dimulai](../../../tests/test_editions.py). Beberapa skenario diulang dalam kelompok berbeda. Sebanyak 19 uji web laporan, TypeScript, ESLint panel dan Ruff berkas baru lulus.

Empat uji akhir lulus setelah penambahan hari libur terbit untuk mutasi, kalender tetap, dua sif dengan BKO serta ringkasan lintas malam. Satu uji terpisah untuk [sif tambahan terbit](../../../tests/test_published_shift_slots.py) juga lulus.

## Batas dan pemulihan

Tidak ada migrasi dan tidak ada penulisan ulang rekap resmi, lampiran foto atau versi payroll. Data lama tanpa riwayat mutasi atau tanggal efektif keluar tidak dapat direkonstruksi secara pasti. Pengaktifan ulang karyawan dengan jeda kerja, perubahan nama, divisi atau jabatan tanpa riwayat lengkap perlu dibandingkan dengan arsip resmi sebelum publikasi. Riwayat divisi dan jabatan tidak tersedia pada setiap catatan. Verifikasi hasil pada data staging yang mewakili variasi tersebut. Jika menyimpang, hentikan penerbitan baru dan pertahankan edisi terkunci beserta bukti audit.
