# Gelombang 16 · Pembacaan lokasi absensi

[Tiket 38](issues/38-skala.md) masih parsial. [Dua pengukuran sebelumnya](perf-wave15.md) menunjukkan 3.100 perintah SQL untuk 50 transaksi bertanda tangan dan 50 pengulangan. Perbedaan beban host membatasi perbandingan waktu antarprofil. Urutan kirim, batas penerimaan, ukuran pool dan persyaratan peningkatan beban tetap sama.

## Perubahan

[Mesin absensi](../../app/attendance/services/attendance_engine.py) kini mengambil organisasi dan kantor sesi melalui satu SELECT dengan JOIN untuk absen masuk dan pulang. Organisasi ditentukan oleh konteks server. Kantor harus cocok dengan organisasi itu dan ID kantor pada sesi yang dikonsumsi. Mesin menyimpan referensi keduanya selama transaksi sehingga pembacaan ulang lewat sesi SQLAlchemy memakai objek yang sama. Zona waktu kantor tetap menentukan hari masuk dan zona waktu organisasi tetap menentukan pencarian catatan terbuka saat pulang.

Perubahan menghemat satu perjalanan ke database ketika kedua objek belum dimuat. Tidak ada cache lintas permintaan atau perubahan skema. Penguncian karyawan, pemeriksaan penempatan dan BKO, validasi kebijakan, penanganan duplikat, bukti serta audit tetap berlaku. Duplikat yang sudah selesai sebelum pemrosesan sesi tidak mendapat penghematan ini.

## Verifikasi

[Uji lokasi](../../tests/test_attendance_units.py) menghitung eksekusi SQL pada satu koneksi sesi baru sampai kedua objek dibaca kembali. Uji juga meminta kantor yang sama melalui organisasi berbeda dan mengharapkan penolakan. Jalankan dari akar repositori memakai PostGIS sementara.

```sh
bash -c "$(cat scripts/test-isolated.sh)" scripts/test-isolated.sh \
  tests/test_attendance_units.py::test_submission_site_single_scoped_read \
  'tests/test_attendance_continuity.py::test_signed_sync[False-False]' \
  tests/test_attendance_api.py::test_checkout_geofence_rejection_and_review_preserve_confirmed_check_in \
  tests/test_attendance_units.py::test_checkout_conflict_distinguishes_completed_workday \
  --show-capture=no --tb=short
```

## Kontrol HTTP dua proses

[Hasil agregat](perf-wave16.json) dari PostGIS dan Redis sementara. Ulangi dari akar proyek dengan perintah berikut.

```sh
bash -c "$(cat scripts/test-isolated.sh)" scripts/test-isolated.sh --mobile-sync-http 50
```

Seluruh 50 transaksi diterima dan 50 pengulangan dikenali. P95 antrean 3,1505 detik, P95 sinkronisasi 3,3278 detik, pengosongan termasuk pengulangan 3,376 detik. Persiapan 22,685 detik di luar lonjakan. Tes lulus dalam 30,07 detik dengan empat peringatan. Dua proses masing-masing mencatat 1.550 perintah SQL. Total 3.100 masih sama dengan kontrol gelombang 15. Penghematan satu SELECT pada pemuatan dua objek baru tidak terbukti menurunkan total SQL profil ini. Beban host berbeda dan hanya ada satu pengukuran baru. Jangan mengaitkan perubahan P95 dengan JOIN saja. Kualifikasi standar 1.000 akun pada host khusus masih diperlukan sebelum beban lebih besar.

Kelima kasus lulus dalam 28,83 detik, termasuk satu SELECT terukur, penolakan kantor lintas organisasi, sinkronisasi bertanda tangan bersamaan, pengulangan setelah gangguan penyimpanan, geofence dan konflik absen pulang. Terdapat dua peringatan deprekasi dari Starlette dan pytest-asyncio. Pemeriksaan Ruff terbatas E9, F dan ASYNC serta git diff --check lulus untuk kedua berkas Python. Ruff penuh masih melaporkan 34 temuan pada dua berkas tersebut, termasuk urutan impor dan penggunaan timezone.utc.
