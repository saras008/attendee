# Gelombang 12 · Optimasi sinkronisasi untuk tiket 38

## Perubahan dan batas

[Gelombang 11](capacity-wave11.md) mencatat 20.100 eksekusi SQL untuk 300 kiriman baru dan 300 pengulangan. Pemeriksaan alur menunjukkan bahwa setiap kiriman baru mengunci pegawai yang sama dua kali dan mencari pasangan kunci yang sama dua kali. [Sinkronisasi](../../app/attendance/services/sync_service.py) kini menggunakan penguncian pegawai dan pemeriksaan duplikasi yang telah dilakukan dalam transaksi tersebut. [Mesin absensi](../../app/attendance/services/attendance_engine.py) memisahkan pemrosesan sesudah penguncian untuk masuk dan pulang. Panggilan langsung tetap mengunci pegawai dan memeriksa kedua kunci.

Penguncian pegawai terjadi sebelum pencarian batch dan tetap berlaku selama savepoint tiap item. Pencarian event dibatasi organisasi dan pegawai, mempertahankan prioritas ID klien untuk sinkronisasi. Duplikasi dalam batch tetap terdeteksi sesudah savepoint sebelumnya ditulis. Konsumsi sesi tetap atomik. Pengujian mencakup tanda tangan, perubahan isi, persaingan kiriman, kegagalan penyimpanan, pengulangan sesudah rollback, GPS, bukti dan status peninjauan. Tidak ada perubahan skema, pool, batas waktu operasional atau ambang kelulusan. Untuk pemulihan, kembalikan perubahan kedua modul bersama dan ulangi regresi.

## Reproduksi

Dari akar proyek jalankan berurutan pada host khusus dengan Docker lokal. Dua perintah terakhir hanya menggunakan PostGIS sementara yang dibuat peluncur.

```sh
.venv/bin/python -m unittest tests.test_scale_workers tests.test_scale_mobile
bash scripts/test-isolated.sh tests/test_sync_lookup.py tests/test_attendance_units.py tests/test_sync_snapshot.py tests/test_attendance_api.py tests/test_attendance_continuity.py tests/test_receipt_durability.py --show-capture=no
bash scripts/test-isolated.sh --mobile-sync-http 1000
```

Skenario HTTP menggunakan dua proses API, masing-masing dengan pool delapan koneksi tanpa overflow. Delapan pengirim melepaskan antrean. Pengulangan memakai ID batch baru dan proses lain. Redis dan penyimpanan sementara dipakai bersama. Persiapan 1.000 akun dan 300 sesi dipisahkan dari pengukuran. Inferensi sintetis dan TCP lokal tanpa TLS tidak mengukur kapasitas produksi.

## Keputusan

Tiket 38 tetap tertahan. Bandingkan kembali [profil dengan dan tanpa pool](verification-38.md) pada host khusus. Profil NullPool berasal dari fixture TestClient, sedangkan API memakai pool terbatas. Ulangi dengan inferensi aktual dan jaringan representatif. Jangan naik ke 5.000 atau 10.000 akun sampai prasyarat tingkat sebelumnya terpenuhi. Target tetap P95 maksimum 60 detik dan pengosongan maksimum 600 detik tanpa kehilangan maupun duplikasi.

## Hasil lokal

- Tujuh tes worker dan urutan tingkat lulus. Urutan 5.000 serta 10.000 diuji lewat simulasi peluncur tanpa membangkitkan beban tingkat itu.
- Sebanyak 49 kasus unik lulus secara gabungan. Pada pengujian pertama 47 lulus dan dua gagal karena ekspektasi ID pada item yang diubah. [Uji transaksi bersamaan](../../tests/test_attendance_continuity.py) kini memastikan kiriman kedua mendapat ID yang sama, sedangkan kiriman dengan isi berubah ditolak tanpa ID sebelum pencarian event. Seluruh empat variasi lulus pada pengulangan dengan `bash scripts/test-isolated.sh tests/test_attendance_continuity.py::test_signed_sync --show-capture=no`. Dua peringatan deprekasi.

- [HTTP 1.000 akun](capacity-wave12.json) lulus pada pytest dalam 816,38 detik termasuk persiapan, 10 peringatan. Semua 300 transaksi unik diterima, 300 pengiriman ulang dikenali, 300 penghitung Redis sesuai. Puncak peminjaman 6 dan 7 koneksi. P95 antrean 23,9814 detik, API 0,9400 detik, sinkronisasi 24,3056 detik, pengosongan 25,061 detik. SQL turun dari 20.100 ke 19.500, tepat dua eksekusi per kiriman baru. P95 lebih tinggi dari gelombang 11 (22,3438 detik). Host berbagi beban dengan pengujian lain selama persiapan. Tidak ada kesimpulan peningkatan kecepatan.
- Setelah pytest selesai, peluncur shell mengembalikan 127 pada baris 259. Berkas peluncur berubah selama pengujian (14.812 menjadi 14.988 byte). Kesalahan merujuk ke isi Python yang dibaca sebagai perintah shell. Pemeriksaan `bash -n scripts/test-isolated.sh` lulus. Untuk menghindari perubahan peluncur di tengah proses gunakan `bash -c "$(cat scripts/test-isolated.sh)" scripts/test-isolated.sh --mobile-sync-http 1000` dari akar proyek.
- Salinan peluncur dalam memori lulus dengan `tests/test_sync_lookup.py --show-capture=no` dan kode keluar 0. Beban HTTP tidak diulang pada peluncur baru. Pemeriksaan Ruff kategori F lulus. Lint penuh mesin absensi masih menandai urutan impor dan kondisi bersarang yang sudah ada.
