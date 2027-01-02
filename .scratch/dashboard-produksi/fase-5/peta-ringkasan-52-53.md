# Fase 5 · Peta lokasi dan ringkasan per shift

Versi kerja lokal dengan migrasi `0119_operations_digest`. Uji memakai kantor dan karyawan sintetis pada PostgreSQL/PostGIS sekali pakai dan Vitest. Peninjauan pemilik operasi dan uji staging masih terbuka.

## Tiket 52

Sebelumnya penanda saling menutupi dan status asing dipetakan sebagai tanpa shift. [Peta](../../../frontend/src/app/(portal)/dashboard/site-map.tsx) kini mengelompokkan penanda menurut perbesaran. Warna kelompok mengacu pada status paling mendesak. Buka angka untuk memilih lokasi. Daftar memuat pilihan yang sama termasuk lokasi tanpa koordinat. Posisi berasal dari lokasi kerja dalam Ringkasan, tanpa pelacakan perangkat.

Insiden kritis dan kekurangan berwarna merah dengan simbol berbeda. Kuning menandai perlunya perhatian, hijau pemenuhan, putih tanpa shift, hitam data tidak tersedia. Jika penyegaran gagal, angka lama tidak ditampilkan pada peta atau daftar. Peringatan SOS tetap terpisah dari permintaan data lainnya. Saat peta gagal dimuat, gunakan daftar lokasi.

## Tiket 53

Sebelumnya tidak ada ringkasan tersimpan per titik waktu. [Worker notifikasi](../../../app/phase6/shift_digest.py) memproses jadwal terbit dan roster dari sumber Ringkasan pada tanggal bertugas hari ini dan kemarin menurut lokasi. Tiga titik waktu memakai awal, separuh durasi nyata dan akhir. Kunci unik memuat lokasi, layanan, tanggal bertugas, shift atau rentang waktu bila tanpa templat, serta tahap. Satu transaksi menulis ringkasan dan permintaan notifikasi bila penerima diatur. Pengiriman eksternal berada di luar tiket.

Panel Ringkasan per shift membaca hingga 30 ringkasan terakhir melalui `GET /api/v1/admin/dashboard/shift-digests`. Server memeriksa akses seluruh lokasi dan membatasi hasil menurut organisasi, lokasi, layanan dan tanggal bertugas. Riwayat hanya memuat agregat. Laporan memuat pemenuhan, masalah aktif, SOS, pemindaian dan insiden patroli atau aktivitas kebersihan jika relevan, serta serah terima. Masalah aktif dan serah terima terbuka menjadi indikator pekerjaan tertunda. Tidak ada identitas individu atau foto dalam ringkasan.

Pengambilan susulan terbatas pada jadwal yang berakhir dalam 24 jam terakhir dan maksimal 60 ringkasan baru per putaran. Ringkasan terlambat diberi keterangan karena dihitung dari data yang tersedia saat diproses. Pergantian kebijakan, penyuntingan jadwal dan koreksi setelah titik waktu dapat mengubah sumber untuk pengambilan susulan. Ringkasan yang tersimpan tetap. Ukur kapasitas worker dan antrean saat banyak lokasi berganti shift bersama di staging.

## Bukti dan pemulihan

- [Tes antarmuka](../../../frontend/src/app/(portal)/dashboard/site-map.test.tsx) bersama `page.test.tsx` lulus 20 tes. Mencakup pengelompokan, kegagalan satu sumber, perubahan filter sebelum respons, serta tanggal lokal pada akhir shift lintas hari. TypeScript dan ESLint lulus untuk berkas terkait.
- [Tes worker dan API](../../../tests/test_shift_digest.py) lulus 3 tes termasuk pemulihan terlambat tanpa pembacaan sesi pribadi, dijalankan dengan `bash scripts/test-isolated.sh tests/test_shift_digest.py`. Shift 22.00–06.00 menghasilkan tiga catatan unik untuk satu tanggal bertugas. Pengulangan tidak menggandakan baris. Permintaan lokasi lain ditolak.
- Terapkan migrasi dan hak akses sebelum mengaktifkan worker. Untuk pemulihan, kembalikan aplikasi dan worker ke revisi sebelumnya tanpa mematikan peringatan darurat. Pertahankan tabel berisi ringkasan. Downgrade skema menolak penghapusan tabel berisi data.
