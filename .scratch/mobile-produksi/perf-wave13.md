# Gelombang 13 · Kapasitas sinkronisasi dan biaya pemeriksaan kalender

**Tiket 38 tetap tertahan.** Batas P95 sinkronisasi 60 detik dan pengosongan termasuk pengulangan 600 detik tetap berlaku. Tidak ada pengujian atau izin perluasan ke 5.000 maupun 10.000 akun. Pengukuran memakai host bersama, dua proses Uvicorn, delapan pengirim, Redis, penyimpanan lokal dan inferensi sintetis. Proses login/pembuatan sesi berada di luar interval sinkronisasi. [Riwayat standar](verification-38.md) masih memuat pelanggaran batas 60 detik.

## Perubahan terukur

- [Kalender](../../app/attendance/services/calendar.py) memeriksa hari libur aktif dan cuti disetujui dalam satu pernyataan PostgreSQL. CASE dengan EXISTS mempertahankan prioritas hari libur. Kedua pemeriksaan menggunakan snapshot yang sama. [Tes](../../tests/test_sync_lookup.py) mendeteksi dua eksekusi sebelum perbaikan ketika hari libur tidak berlaku. Penghitungan hanya mencakup pembacaan kalender sesudah data uji disiapkan. Pengujian mencakup isolasi organisasi, pegawai, batas tanggal inklusif, hari libur tidak aktif, cuti batal dan tumpang tindih.
- [Peluncur](../../scripts/scale_mobile.py) memakai salinan skrip isolasi yang dibaca sekali untuk seluruh urutan tingkat. Ketika satu pengirim gagal, tugas yang masih menunggu berhenti mengirim. Tugas aktif tetap diselesaikan dan penyebab kegagalan diteruskan. [Tes penjadwalan](../../tests/test_scale_mobile.py) memakai simulasi tanpa koneksi eksternal.
- [HTTP](../../tests/test_mobile_sync_http.py) kini memakai penjadwal yang sama dengan [simulasi standar](../../tests/test_pilot_capacity.py), tetap mengulang setiap transaksi langsung pada proses lain. P95 dihitung dengan peringkat terdekat dan dibandingkan sebelum pembulatan. Nilai 60,00004 detik gagal meski tampilan satu desimal dalam milidetik menunjukkan 60.000,0. Hasil baru juga melaporkan P95 pengulangan, waktu persiapan dan beban host satu menit pada awal dan akhir lonjakan.

Tidak ada migrasi, modifikasi pool, perubahan kontrak API, aktivasi layanan atau pengubahan batas. Untuk mengembalikan pembacaan kalender lama, pulihkan fungsi non_work_reason dengan dua pembacaan berurutan lalu ulangi regresi dan pengukuran. Jangan mengubah pemeriksaan organisasi maupun prioritas bisnis.

## Reproduksi dengan PostGIS sementara

Jalankan dari akar proyek pada host pengujian khusus. Jangan jalankan rangkaian seluruh tingkat selama hasil sebelumnya masih tertahan. Gunakan mode HTTP 1.000 hanya untuk diagnosis pengulangan tingkat yang pernah diuji.

```sh
.venv/bin/python -m unittest tests.test_scale_mobile tests.test_scale_workers
bash -c "$(cat scripts/test-isolated.sh)" scripts/test-isolated.sh tests/test_sync_lookup.py tests/test_driver_mobile.py tests/test_attendance_continuity.py::test_signed_sync tests/test_attendance_units.py --show-capture=no
bash -c "$(cat scripts/test-isolated.sh)" scripts/test-isolated.sh --mobile-sync-http 50
bash -c "$(cat scripts/test-isolated.sh)" scripts/test-isolated.sh --mobile-sync-http 1000
```

## Hasil regresi

Sembilan pengujian penjadwalan dan worker lulus. Pada PostGIS sementara, tes penghitung kalender gagal pada kode lama dengan dua eksekusi SQL. Setelah perubahan, 24 tes termasuk pengujian kalender, dasbor pengemudi, tanda tangan, pengulangan dan perhitungan absensi lulus dengan dua peringatan deprekasi. Pemeriksaan kalender memakai satu eksekusi untuk seluruh kasus uji. Pengujian tersebut selesai selama fase persiapan akun dan tidak berimpitan dengan lonjakan HTTP.

## Pengukuran 1–2 Januari 2027 WIB

Basis 86b6f0a dan perubahan lokal. [Data tersanitasi](perf-wave13.json) berisi tiga pelaksanaan berurutan, hasil tiap proses, waktu respons HTTP dalam UTC dan jumlah kontainer PostGIS termasuk fixture. Ketiga proses pytest dan peluncur keluar dengan kode 0. Masing-masing menghasilkan 10, 4 dan 10 peringatan deprekasi. Semua bukti, identitas transaksi, pencocokan organisasi/pegawai dan penghitung Redis sesuai.

| Revisi | Akun | Unik | Pengulangan | SQL | P95 antrean (dtk) | P95 API (dtk) | P95 sinkronisasi (dtk) | Selesai dengan retry (dtk) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Kontrol sebelum perubahan | 1.000 | 300 | 300 | 19.500 | 16,1277 | 0,9627 | 16,3385 | 16,767 |
| Kalender dan penjadwal baru | 50 | 50 | 50 | 3.200 | 9,2884 | 4,8774 | 9,5707 | 9,646 |
| Kalender dan penjadwal baru | 1.000 | 300 | 300 | 19.200 | 28,9348 | 2,0469 | 30,3920 | 32,261 |

Rasio berhasil 100% untuk setiap pelaksanaan. Satu transaksi unik beserta retry membutuhkan rata-rata 65 eksekusi SQL pada kontrol dan 64 pada kedua pengukuran baru. Penurunan 300 eksekusi pada 1.000 akun sesuai penghematan satu panggilan per pembacaan kalender biasa. P95 pengulangan revisi baru 2,7436 detik untuk 50 akun dan 0,4830 detik untuk 1.000 akun. Waktu pengosongan dihitung setelah seluruh retry selesai. P95 antrean dan P95 API dihitung terpisah sehingga tidak dapat dijumlahkan.

**Belum ada bukti percepatan.** P95 akhir 30,392 detik lebih tinggi dari kontrol 16,3385 dan [gelombang 12](capacity-wave12.md) 24,3056 detik. Di host delapan CPU logis, sampel beban satu menit saat lonjakan kontrol 14,72 dan empat kontainer PostGIS. Ketika lonjakan 1.000 akun kedua sampel 12,48 lalu 11,58 dengan lima kontainer PostGIS. Sampel diambil setiap 20 detik pada kontrol dan 15 detik pada revisi baru. Selama lonjakan 50 akun sampel 20,89 dengan empat kontainer. Angka tersebut tidak mengisolasi pengaruh kompetisi CPU, jalur jaringan mesin virtual dan beban basis data lain. Puncak peminjaman kontrol 6/6 dan revisi 1.000 sebesar 7/7 pada batas delapan per proses.

Pertahankan status tertahan. Ulangi pembandingan berurutan dengan urutan dibalik dan sumber daya khusus, termasuk profil standar yang pernah gagal, serta pantau latensi basis data sebelum menilai dampak kode terhadap waktu. Gunakan beban wajah aktual dan jaringan representatif untuk keputusan perluasan.
