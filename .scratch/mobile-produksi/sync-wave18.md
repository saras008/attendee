# Gelombang 18 · Pembacaan awal sinkronisasi

Tiket 03, 30 dan 38. [Layanan sinkronisasi](../../app/attendance/services/sync_service.py) sekarang memeriksa batch dan kejadian pertama dengan satu pernyataan SQL setelah mengunci serta memvalidasi ulang karyawan. Sebelumnya, permintaan sah dengan ID batch baru melakukan dua pembacaan terpisah untuk kedua hal itu. Untuk ID batch yang sudah tersimpan, layanan tetap memeriksa kecocokan isi dan identitas perangkat terhadap catatan tersimpan. Tidak ada perubahan skema atau format tanda terima.

Kedua relasi dibatasi ke organisasi dan karyawan yang sama. Pencarian berdasarkan ID kejadian klien tetap didahulukan daripada kunci idempotensi jika kedua kunci mengarah ke hasil berbeda. Data kejadian yang terbaca lebih awal hanya digunakan setelah pemeriksaan izin dan tanda tangan yang berlaku. Item kedua dan seterusnya tetap dibaca saat diproses agar melihat hasil item sebelumnya dalam batch yang sama.

## Verifikasi

Pada 2 Januari 2027 WIB, dua tes lulus dalam 13,80 detik di PostGIS sementara. Terdapat dua peringatan deprekasi dari Starlette dan pytest-asyncio. Ruff dan pemeriksaan spasi perubahan lulus.

- [Tes pembacaan](../../tests/test_sync_replay_read.py) menghitung satu pernyataan SQL per pemeriksaan saat hasil kosong, kunci bertentangan, batch ditemukan, organisasi berbeda atau karyawan berbeda.
- [Tes kontinuitas](../../tests/test_attendance_continuity.py) memeriksa penolakan tanda tangan salah, kegagalan penyimpanan, pengulangan bersamaan, pengulangan dalam satu batch, perubahan isi dan pengulangan pada ID batch baru.

```sh
bash -c "$(cat scripts/test-isolated.sh)" scripts/test-isolated.sh \
  tests/test_sync_replay_read.py \
  'tests/test_attendance_continuity.py::test_signed_sync[False-False]' \
  --show-capture=no --tb=short
.venv/bin/ruff check app/attendance/services/sync_service.py tests/test_sync_replay_read.py
```

Satu pernyataan hanya mencakup pembacaan batch dan kejadian pertama. Hasil ini belum mengukur seluruh transaksi atau memastikan batas P95. Profil beban tetap mengikuti prosedur kualifikasi tiket 38.
